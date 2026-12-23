"""Record only changed rows in the owning SQLite transaction."""

import json
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar

from . import automations, migrations

active = ContextVar("reversible_action", default=None)
TABLES = {
    "tasks",
    "goals",
    "goal_versions",
    "goal_pauses",
    "activities",
    "activity_goals",
    "reminder_links",
    "personal_reminders",
    "event_details",
    "notifications",
    "wake_rules",
    "wake_overrides",
    "automation_rules",
}
TOOLS = {
    "change_plan",
    "archive_goal",
    "change_reminder",
    "change_schedule",
    "change_wake",
    "link_wake",
}
RETENTION = 30 * 86400


def save(db, device, scopes, title, payload, key=None):
    db.execute(
        "INSERT INTO action_history VALUES(?,?,?,?,?,'available',?)",
        (
            key or uuid.uuid4().hex,
            device,
            json.dumps(sorted(scopes)),
            title[:180],
            time.time(),
            json.dumps(payload),
        ),
    )


def purge(db):
    cutoff = time.time() - RETENTION
    db.execute("DELETE FROM action_history WHERE created<?", (cutoff,))
    db.execute("DELETE FROM calendar_batches WHERE created<?", (cutoff,))


@contextmanager
def track(db):
    action = active.get()
    if not action or not migrations.active():
        yield
        return
    ctx, name, args, scope = action
    changes = {}
    schemas = {}

    def record(table, mode, *values):
        columns, keys = schemas[table]
        size = len(columns)
        old = dict(zip(columns, values[:size])) if mode != "INSERT" else None
        new = dict(zip(columns, values[-size:])) if mode != "DELETE" else None
        key = (table, tuple((old or new)[k] for k in keys))
        if key not in changes:
            changes[key] = [table, keys, old, new]
        else:
            changes[key][3] = new

    db.create_function("record_action", -1, record)
    db.execute("PRAGMA recursive_triggers=ON")
    for table in TABLES:
        info = db.execute(f"PRAGMA table_info({table})").fetchall()
        if not info:
            continue
        columns = [r["name"] for r in info]
        keys = [r["name"] for r in info if r["pk"]]
        schemas[table] = columns, keys
        for mode, refs in (
            ("INSERT", ["NEW"]),
            ("UPDATE", ["OLD", "NEW"]),
            ("DELETE", ["OLD"]),
        ):
            fields = ",".join(f'{ref}."{col}"' for ref in refs for col in columns)
            db.execute(f"""CREATE TEMP TRIGGER log_{table}_{mode} AFTER {mode} ON {table}
                BEGIN SELECT record_action('{table}','{mode}',{fields}); END""")
    yield
    rows = [r for r in changes.values() if r[2] != r[3]]
    if not rows:
        return
    scopes = {scope}
    if any(r[0] == "personal_reminders" for r in rows):
        scopes.add("nova.automations")
    if any(r[0].startswith("wake_") for r in rows):
        scopes.update(["home.tv", "home.lights"])
    if name == "link_wake" or args.get("commitment"):
        scopes.add("calendar.read")
    if any(
        (r[2] or r[3]).get("source", "")
        and str((r[2] or r[3])["source"]).startswith("gym")
        for r in rows
    ):
        scopes.add("gym.read")
    label = args.get("action", name).replace("_", " ")
    title = args.get("title") or next(
        ((r[3] or r[2]).get("title") for r in rows if (r[3] or r[2]).get("title")), ""
    )
    save(
        db,
        ctx.device.id,
        scopes,
        f"{label.capitalize()} {title}".strip(),
        {"rows": rows},
    )


def restore(db, rows):
    db.execute("PRAGMA defer_foreign_keys=ON")
    for table, keys, old, new in reversed(rows):
        if table not in TABLES:
            raise ValueError("Unsupported action")
        info = db.execute(f"PRAGMA table_info({table})").fetchall()
        columns = [r["name"] for r in info]
        if keys != [r["name"] for r in info if r["pk"]] or not keys:
            raise ValueError("Schema changed")
        where = " AND ".join(f'"{k}" IS ?' for k in keys)
        params = [(old or new)[k] for k in keys]
        current = db.execute(f"SELECT * FROM {table} WHERE {where}", params).fetchone()
        if (dict(current) if current else None) != new:
            raise ValueError("A later change prevents undo")
        if table == "personal_reminders":
            if (
                old
                and old["status"] in ("queued", "scheduled")
                and old["due"] <= time.time()
            ):
                raise ValueError("The original reminder is already due")
            if db.execute(
                "SELECT 1 FROM notifications WHERE event=? AND attempted IS NOT NULL",
                params,
            ).fetchone():
                raise ValueError("Delivery already attempted")
        if old is None:
            db.execute(f"DELETE FROM {table} WHERE {where}", params)
        elif new is None:
            db.execute(
                f"INSERT INTO {table} VALUES({','.join('?' for _ in columns)})",
                [old[k] for k in columns],
            )
        else:
            fields = ",".join(f'"{k}"=?' for k in columns)
            db.execute(
                f"UPDATE {table} SET {fields} WHERE {where}",
                [old[k] for k in columns] + params,
            )


def available(db, device, key=None):
    rows = db.execute(
        """SELECT * FROM action_history WHERE device=? AND state='available'
        AND created>? AND (? IS NULL OR id=?) ORDER BY created DESC LIMIT 30""",
        (device.id, time.time() - RETENTION, key, key),
    )
    return [r for r in rows if all(device.allows(s) for s in json.loads(r["scopes"]))]


def listing(device):
    with automations.connection() as db:
        return [
            {k: r[k] for k in ("id", "title", "created")} for r in available(db, device)
        ]


async def undo(args, ctx):
    from . import calendar_service, devices

    done = []
    for _ in range(1 if args.get("id") else args.get("count", 1)):
        device = devices.get_active(ctx.device.id)
        if not device or device.scopes != ctx.device.scopes:
            return {"ok": False, "error": "Access changed"}
        try:
            with automations.connection(transaction=True) as db:
                rows = available(db, device, args.get("id"))
                if not rows:
                    raise ValueError("No matching reversible action")
                row = rows[0]
                payload = json.loads(row["payload"])
                remote = "calendar" in payload
                if not remote:
                    restore(db, payload["rows"])
                    db.execute(
                        "UPDATE action_history SET state='undone' WHERE id=?",
                        (row["id"],),
                    )
            if remote:
                result = await calendar_service._call(
                    "undo", {"id": row["id"], "device": device.id}
                )
                if result.get("status") != "undone":
                    return {"ok": False, "undone": done, "result": result}
            done.append(row["title"])
        except ValueError as exc:
            return {"ok": False, "undone": done, "error": str(exc)}
    return {"status": "undone", "undone": done}
