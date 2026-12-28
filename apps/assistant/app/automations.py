"""User-owned Markdown instructions, explicit dated plans, and scheduled reminders."""

from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
import json
import time
import re
from uuid import uuid4

from . import migrations, audit, nova_config, store

PATH = "automations.md"
HEADER = "# NOVA automations\n\nStanding instructions and pending one-off requests.\n"
HEADING = re.compile(r"^## ([a-f0-9]{16}) · (recurring|once)$", re.M)


def ensure_file():
    if migrations.active():
        return
    target = store.path(PATH)
    with store.file_lock(target):
        if not target.exists():
            write({})


def load(db):
    return {r["id"]: json.loads(r["record"]) for r in db.execute(
        "SELECT * FROM automation_rules WHERE state='active' ORDER BY id")}


def save(db, key, rule, state):
    raw = json.dumps(rule, sort_keys=True)
    rev = db.execute("""INSERT INTO automation_rules VALUES(?,?,1,?)
        ON CONFLICT(id) DO UPDATE SET record=excluded.record,revision=revision+1,state=excluded.state
        RETURNING revision""", (key, raw, state)).fetchone()[0]
    db.execute("INSERT INTO automation_revisions VALUES(?,?,?,?,?)", (key, rev, raw, state, time.time()))


def read():
    if migrations.active():
        with connection() as db:
            return load(db)
    return read_file()


def read_file():
    path = store.data_dir() / PATH
    if not path.exists():
        return {}
    text = path.read_text()
    headings = list(HEADING.finditer(text))
    if len(headings) != len(re.findall(r"^## ", text, re.M)):
        raise ValueError("Invalid automation heading. Use the format written by Nova.")
    rules = {}
    if not headings and text.strip() not in ("", HEADER.strip()):
        raise ValueError("Unrecognized rule file")
    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        instruction = text[match.end():end].strip()
        rule = {"kind": match[2]}
        if instruction.startswith("Saved: "):
            saved, _, instruction = instruction.partition("\n")
            rule["saved_at"] = datetime.fromisoformat(saved.removeprefix("Saved: ")).isoformat()
        if match[1] in rules or not instruction.strip():
            raise ValueError("Duplicate or empty automation")
        rules[match[1]] = rule | {"instruction": instruction.strip()}
    return rules


def write(rules):
    if migrations.active():
        raise RuntimeError("Legacy rule writer inactive")
    store.atomic_write(store.path(PATH), render(rules))


def render(rules):
    sections = [HEADER]
    for key, rule in rules.items():
        stamp = f"Saved: {rule['saved_at']}\n\n" if "saved_at" in rule else ""
        sections.append(f"## {key} · {rule['kind']}\n\n{stamp}{rule['instruction']}\n")
    return "\n".join(sections)


def clean(value, length):
    value = " ".join(value.split())
    if not 1 <= len(value) <= length:
        raise ValueError(f"Text must contain 1 to {length} characters")
    return value


@contextmanager
def connection(*, transaction=False):
    with closing(store.connect("events.db")) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS personal_reminders (
                id TEXT PRIMARY KEY, rule_id TEXT, local_day TEXT NOT NULL,
                due REAL NOT NULL, expires REAL NOT NULL, title TEXT NOT NULL,
                body TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'scheduled'
            );
            CREATE TABLE IF NOT EXISTS automation_plans (
                local_day TEXT PRIMARY KEY, instruction TEXT NOT NULL, updated REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS planner_runs (
                local_day TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, status TEXT NOT NULL,
                attempts INTEGER NOT NULL, available REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS consumed_automations (
                id TEXT PRIMARY KEY, instruction TEXT NOT NULL, event_id TEXT NOT NULL
            );
        """)
        from . import schedule
        schedule.schema(db)
        if transaction:
            db.execute("BEGIN IMMEDIATE")
        if transaction:
            from . import action_history
            with action_history.track(db):
                yield db
        else:
            yield db
        if transaction:
            db.commit()


def cancel(db, *, reminder_id=None, rule_id=None, status="cancelled"):
    field, key = ("id", reminder_id) if reminder_id else ("rule_id", rule_id)
    rows = db.execute(f"""UPDATE personal_reminders SET status=?
        WHERE {field}=? AND status IN ('scheduled','queued')
        RETURNING id""", (status, key)).fetchall()
    for row in rows:
        db.execute("UPDATE notifications SET status='cancelled' WHERE event=? AND status='queued'", (row["id"],))
    return bool(rows)


def change_rule(args, ctx):
    action, key = args["action"], args.get("id")
    with store.file_lock(store.path(PATH)):
        rules = read()
        old = rules.get(key)
        if old and "schedule" in old and action=="edit":
            raise ValueError("Use change_schedule replace for a clock rule")
        if action != "add" and old is None:
            raise ValueError("Automation not found")
        if action == "remove":
            del rules[key]
        else:
            key = key if action == "edit" else uuid4().hex[:16]
            instruction = clean(args.get("instruction") or "", 1000)
            if instruction.startswith("## "):
                raise ValueError("Use a plain-language instruction")
            rules[key] = {"kind": args.get("kind") or (old or {}).get("kind") or "recurring",
                          "instruction": instruction, "saved_at": datetime.now(nova_config.zone()).isoformat()}
        if migrations.active():
            from . import notifications
            with connection(transaction=True) as db:
                if old:
                    notifications.schema(db)
                    cancel(db, rule_id=key)
                save(db, key, rules.get(key, old), "removed" if action == "remove" else "active")
        elif old:
            from . import notifications
            with connection(transaction=True) as db:
                notifications.schema(db)
                cancel(db, rule_id=key)
        if not migrations.active():
            write(rules)
    audit.state_change(store_name="automations", reason=action, evidence=ctx.user_text,
                       explicit=True, automation_id=key, old=old, new=rules.get(key))
    return {"ok": True, "id": key, "rule": rules.get(key), "scheduled": False,
            "note": "Removed rule." if action == "remove" else "Saved rule. The planner will evaluate it; no concrete delivery is guaranteed by this edit."}


def change_reminder(args, ctx):
    from . import notifications
    action = args["action"]
    key = args.get("id") if action != "add" else f"voice-{uuid4().hex}"
    with connection(transaction=True) as db:
        notifications.schema(db)
        if action != "add" and db.execute("SELECT 1 FROM event_details WHERE id=?", (key,)).fetchone():
            raise ValueError("Use change_schedule for this event")
        status = "dismissed" if action == "remove" else "cancelled"
        if action != "add" and not cancel(db, reminder_id=key, status=status):
            raise ValueError("No pending reminder with that ID")
        if action == "edit":
            # A user edit owns this occurrence from now on.
            db.execute("UPDATE personal_reminders SET rule_id=NULL WHERE id=?", (key,))
        if action != "remove":
            from . import schedule
            now = datetime.now(schedule.zone_for(db))
            delay = args.get("delay_minutes")
            if (delay is None) == ("at" not in args):
                raise ValueError("Provide exactly one of at and delay_minutes")
            due = (datetime.fromtimestamp(now.timestamp() + delay * 60, now.tzinfo)
                   if delay is not None else datetime.fromisoformat(args["at"]))
            if due.utcoffset() is None or due.timestamp() <= now.timestamp():
                raise ValueError("Choose a future date, with an explicit UTC offset")
            insert(db, key, None, due, clean(args["title"], 100), clean(args["body"], 400))
    audit.state_change(store_name="reminders", reason=action, evidence=ctx.user_text,
                       explicit=True, reminder_id=key)
    return {"ok": True, "id": key, "status": "cancelled" if action == "remove" else "scheduled",
            **({"at": due.astimezone(now.tzinfo).isoformat(), "zone":str(now.tzinfo)} if action != "remove" else {})}


def insert(db, key, rule_id, due, title, body, mode="reminder"):
    expiry = due.timestamp() + nova_config.load()["reminder_expiry_minutes"] * 60
    day = due.astimezone(nova_config.zone()).date().isoformat()
    changed = db.execute("""INSERT INTO personal_reminders (id,rule_id,local_day,due,expires,title,body,mode)
        VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET rule_id=excluded.rule_id,
        local_day=excluded.local_day,due=excluded.due,expires=excluded.expires,title=excluded.title,
        body=excluded.body,mode=excluded.mode,status='scheduled'
        WHERE personal_reminders.rule_id IS excluded.rule_id
        AND personal_reminders.status IN ('scheduled','queued','cancelled')""",
        (key, rule_id, day, due.timestamp(), expiry, title, body, mode))
    if changed.rowcount:
        db.execute("DELETE FROM notifications WHERE event=? AND status IN ('queued','cancelled')", (key,))


def record_plan(args, ctx):
    day = date.fromisoformat(args["date"])
    now = datetime.now(nova_config.zone())
    if not now.date() <= day <= now.date() + timedelta(days=366):
        raise ValueError("Plan date must be today or within the next year")
    instruction = clean(args["plan"], 1000)
    with store.file_lock(store.path(PATH)), connection(transaction=True) as db:
        changed = db.execute("""INSERT INTO automation_plans VALUES (?,?,?) ON CONFLICT(local_day)
            DO UPDATE SET instruction=excluded.instruction, updated=excluded.updated
            WHERE instruction<>excluded.instruction""",
            (day.isoformat(), instruction, now.timestamp()))
        if changed.rowcount:
            db.execute("DELETE FROM planner_runs WHERE local_day=?", (day.isoformat(),))
    audit.state_change(store_name="automation_plans", reason="explicit dated plan", evidence=ctx.user_text,
                       explicit=True, local_day=day.isoformat())
    return {"ok": True, "date": day.isoformat(), "note": "Saved plan for reminder reconciliation."}


def listing():
    with connection() as db:
        reminders = db.execute("""SELECT id,rule_id,due,title,body,status FROM personal_reminders
            WHERE status IN ('scheduled','queued') ORDER BY due LIMIT 50""").fetchall()
    zone = nova_config.zone()
    return {"rules": read(), "reminders": [dict(row) | {"at": datetime.fromtimestamp(row["due"], zone).isoformat()} for row in reminders]}


def queue_due():
    from . import notifications

    stamp = datetime.now().timestamp()
    with connection(transaction=True) as db:
        notifications.schema(db)
        enqueue(db, stamp)


def enqueue(db, stamp):
    from . import event_runs
    db.execute("""UPDATE personal_reminders SET status='expired'
        WHERE expires<=? AND status IN ('scheduled','queued')""", (stamp,))
    for row in db.execute("""SELECT r.id,d.interaction FROM personal_reminders r
            JOIN event_details d USING(id) WHERE r.status='scheduled' AND r.due<=?
            AND d.interaction IS NOT NULL""",(stamp,)).fetchall():
        event_runs.eligible(db,row,stamp)
    db.execute("""INSERT OR IGNORE INTO notifications(event,day,created,expires,status)
        SELECT r.id,r.local_day,?,r.expires,'queued' FROM personal_reminders r
        LEFT JOIN event_details d USING(id) WHERE r.status='scheduled' AND r.due<=?
        AND coalesce(d.handler,'notify')='notify' AND d.condition IS NULL""",(stamp,stamp))
    db.execute("""UPDATE personal_reminders SET status='queued' WHERE status='scheduled'
        AND id IN (SELECT event FROM notifications WHERE status='queued')""")
