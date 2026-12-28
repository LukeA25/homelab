"""Occurrence metadata for the existing personal_reminders queue. All writes use its transaction."""

import json
import time
from calendar import monthrange
from datetime import date, datetime, timedelta
from datetime import time as clock
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import automations, notifications, nova_config, store

SQL = """
CREATE TABLE IF NOT EXISTS travel_zone(id INTEGER PRIMARY KEY CHECK(id=1), zone TEXT, observed REAL);
CREATE TABLE IF NOT EXISTS event_details(
 id TEXT PRIMARY KEY REFERENCES personal_reminders(id), owner TEXT, handler TEXT NOT NULL,
 zone TEXT, created REAL, parent TEXT, depth INTEGER DEFAULT 0, condition TEXT,
 attempts INTEGER DEFAULT 0, lease REAL, revision INTEGER DEFAULT 1, result TEXT,
 interaction TEXT, manual INTEGER DEFAULT 0, follow_minutes INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS related ON event_details(interaction);
CREATE TABLE IF NOT EXISTS invitations(
 id TEXT PRIMARY KEY, device TEXT NOT NULL, topic TEXT, state TEXT, expires REAL,
 minutes INTEGER, repeats INTEGER DEFAULT 0, thread TEXT, until REAL, updated REAL);
CREATE INDEX IF NOT EXISTS due_reminders ON personal_reminders(status,due);
"""


def schema(db):
    for sql in SQL.split(";"):
        if sql.strip():
            db.execute(sql)


def zone_for(db, name="local"):
    if name == "local":
        row = db.execute("SELECT zone FROM travel_zone").fetchone()
        if not row or not row[0]:
            return nova_config.zone()
        name = row[0]
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError("Use an IANA zone such as America/New_York") from exc


def resolve(day, wall, zone):
    # First fold only. Normalize nonexistent spring times forward by the gap.
    stamp = datetime.combine(day, clock.fromisoformat(wall), zone).timestamp()
    return datetime.fromtimestamp(stamp, zone)


def change_zone(db, name, observed, now):
    if name != "home":
        if name == "local":
            raise ValueError("Specify an IANA zone or home")
        zone_for(db, name)
    if not now - 3600 <= observed <= now + 5:
        return False
    changed = db.execute(
        """INSERT INTO travel_zone VALUES(1,?,?) ON CONFLICT(id)
        DO UPDATE SET zone=excluded.zone, observed=excluded.observed
        WHERE excluded.observed>travel_zone.observed""",
        (None if name == "home" else name, observed),
    )
    if changed.rowcount:
        expand(db, now, travel=True)
    return bool(changed.rowcount)


def days(start, today, spec):
    """Keep a fortnight visible and always include the next sparse recurrence."""
    first = max(start, today - timedelta(days=1))
    if spec["unit"] == "month":
        elapsed = (first.year - start.year) * 12 + first.month - start.month
        month = start.year * 12 + start.month - 1 + elapsed - elapsed % spec["every"]
        for i in range(3):
            y, m = divmod(month + i * spec["every"], 12)
            if y > 9999:
                return
            day = date(y, m + 1, min(start.day, monthrange(y, m + 1)[1]))
            if day >= first:
                yield day
                if day > today:
                    return
    else:
        step = spec["every"] * (7 if spec["unit"] == "week" else 1)
        day = first + timedelta(days=(start - first).days % step)
        while True:
            yield day
            if day > today + timedelta(days=14):
                return
            day += timedelta(days=step)


def lifetime(spec):
    # Leave room for two subsequent invitations only for explicitly enabled policies.
    return 60 * max(nova_config.load()["reminder_expiry_minutes"], 3 * spec["follow_minutes"])


def expand(db, now, travel=False):
    for key, rule in automations.load(db).items():
        spec = rule.get("schedule")
        if not spec or (travel and spec["zone"] != "local"):
            continue
        zone = zone_for(db, spec["zone"])
        today = datetime.fromtimestamp(now, zone).date()
        start = date.fromisoformat(spec["start"])
        # Include yesterday for restart catch-up and crossings of midnight.
        for day in days(start, today, spec):
            for wall in spec["times"]:
                event = f"slot-{key}-{day}-{wall}"
                due = resolve(day, wall, zone)
                old = db.execute(
                    """SELECT r.*,d.manual FROM personal_reminders r
                    JOIN event_details d USING(id) WHERE id=?""",
                    (event,),
                ).fetchone()
                if old:
                    if old["manual"] or old["status"] not in ("scheduled", "cancelled"):
                        continue
                    if old["status"] == "scheduled" and (not travel or old["due"] <= now):
                        continue
                if (not old or old["status"] == "cancelled") and due.timestamp() < max(
                    rule["since"], now - 86400
                ):
                    continue
                automations.insert(db, event, key, due, spec["title"], spec["body"], spec["mode"])
                if spec["follow_minutes"]:
                    db.execute(
                        "UPDATE personal_reminders SET expires=? WHERE id=?",
                        (due.timestamp() + lifetime(spec), event),
                    )
                db.execute(
                    """INSERT INTO event_details(id,owner,handler,zone,created,follow_minutes)
                    VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET zone=excluded.zone,
                    handler=excluded.handler,follow_minutes=excluded.follow_minutes,
                    revision=revision+1,lease=NULL,attempts=0""",
                    (event, rule["owner"], spec["handler"], str(zone), now, spec["follow_minutes"]),
                )


def content(args):
    mode = args.get("mode", "reminder")
    follow = args.get("follow_minutes", 0)
    if follow and mode != "conversation":
        raise ValueError("Follow-ups require a conversation invite")
    return {
        "title": automations.clean(args["title"], 100),
        "body": automations.clean(args["body"], 400),
        "mode": mode,
        "follow_minutes": follow,
        "handler": args.get("handler", "notify"),
    }


def rule_edit(db, args, owner, now):
    action = args["action"]
    key = args.get("id") if action != "repeat" else uuid4().hex[:16]
    old = db.execute("SELECT * FROM automation_rules WHERE id=?", (key,)).fetchone()
    if args.get("condition"):
        raise ValueError("Conditions require an expiring one-off event")
    if action in ("pause", "resume", "delete"):
        if not old or old["state"] not in ("paused", "active"):
            raise ValueError("Unknown rule")
        rule = json.loads(old["record"])
        state = {"pause": "paused", "resume": "active", "delete": "removed"}[action]
        if action == "resume" and "schedule" in rule:
            rule["since"] = now
    else:
        if action == "replace" and (not old or old["state"] not in ("active", "paused")):
            raise ValueError("Unknown rule")
        spec = content(args)
        times = sorted(set(args["times"].split(",")))
        if len(times) > 8 or any(clock.fromisoformat(t).strftime("%H:%M") != t for t in times):
            raise ValueError("Use up to eight comma-separated HH:MM times")
        zone = args.get("zone", "local")
        local = datetime.fromtimestamp(now, zone_for(db, zone))
        start = date.fromisoformat(args.get("start", str(local.date())))
        spec.update(
            zone=zone, times=times, start=str(start), unit=args["unit"], every=args.get("every", 1)
        )
        rule = {
            "kind": "recurring",
            "instruction": automations.clean(args["instruction"], 1000),
            "schedule": spec,
            "owner": owner,
            "since": now,
            "saved_at": local.isoformat(),
        }
        state = "active"
    if old:
        automations.cancel(db, rule_id=key)
        db.execute(
            "DELETE FROM planner_runs WHERE status='done' AND local_day>=?",
            (str(datetime.fromtimestamp(now, nova_config.zone()).date()),),
        )
    automations.save(db, key, rule, state)
    expand(db, now)
    response = {"id": key, "state": state, "rule": rule}
    if state == "active" and "schedule" in rule:
        spec = rule["schedule"]
        zone = zone_for(db, spec["zone"])

        due = db.execute(
            "SELECT min(due) FROM personal_reminders WHERE rule_id=? AND status='scheduled' AND due>=?",
            (key, now),
        ).fetchone()[0]
        if due is not None:
            response.update(at=datetime.fromtimestamp(due, zone).isoformat(), zone=str(zone))
    return response


def when(value):
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("Use an ISO 8601 date and time with a UTC offset") from None
    if stamp.utcoffset() is None:
        raise ValueError("Include the UTC offset")
    return stamp.timestamp()


def scheduled_time(args, now, *, default=None):
    if "delay_minutes" in args:
        if args.get("at", "").strip():
            raise ValueError("Choose either a clock time or a delay")
        return now + args["delay_minutes"] * 60
    if "at" in args:
        return when(args["at"])
    if default is None:
        raise ValueError("Provide a time or delay")
    return default


def create(
    db,
    spec,
    owner,
    now,
    due,
    expires,
    *,
    parent=None,
    depth=0,
    interaction=None,
    condition=None,
    key=None,
):
    if not now <= due < expires or depth > 3:
        raise ValueError("Outside the event window or child budget")
    key = key or "evt-" + uuid4().hex
    zone = zone_for(db)
    automations.insert(
        db,
        key,
        spec.get("rule_id"),
        datetime.fromtimestamp(due, zone),
        spec["title"],
        spec["body"],
        spec["mode"],
    )
    db.execute("UPDATE personal_reminders SET due=?,expires=? WHERE id=?", (due, expires, key))
    db.execute(
        """INSERT INTO event_details(id,owner,handler,zone,created,parent,depth,condition,
        interaction,follow_minutes) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (
            key,
            owner,
            spec["handler"],
            str(zone),
            now,
            parent,
            depth,
            condition,
            interaction,
            spec["follow_minutes"],
        ),
    )
    return key


def inspect(db, device, key=None):
    zone = zone_for(db)
    events = [
        dict(row)
        for row in db.execute(
            """SELECT r.*,d.handler,d.zone,d.parent,d.result,
        d.condition,d.attempts,d.manual,d.interaction,n.status AS transport FROM personal_reminders r
        LEFT JOIN event_details d ON r.id=d.id LEFT JOIN notifications n ON r.id=n.event
        WHERE (? IS NULL OR r.id=?) ORDER BY r.status IN ('scheduled','queued') DESC,
        abs(r.due-?) LIMIT 40""",
            (key, key, time.time()),
        )
    ]
    for row in events:
        row["at"] = datetime.fromtimestamp(row["due"], zone).isoformat()
    return {
        "zone": str(zone),
        "home": str(nova_config.zone()),
        "fallback": not db.execute("SELECT 1 FROM travel_zone WHERE zone IS NOT NULL").fetchone(),
        "events": events,
        "rules": [
            dict(r) | {"record": json.loads(r["record"])}
            for r in db.execute(
                "SELECT * FROM automation_rules WHERE state IN ('active','paused') AND (? IS NULL OR id=?)",
                (key, key),
            )
        ],
        "outbox": [
            dict(r)
            for r in db.execute(
                """SELECT event,status,created,expires,attempted FROM notifications
            WHERE (? IS NULL OR event=?) ORDER BY status='queued' DESC,created DESC LIMIT 40""",
                (key, key),
            )
        ],
        "interactions": [
            dict(r)
            for r in db.execute(
                """SELECT id,topic,state,expires,until FROM invitations
            WHERE device=? AND (? IS NULL OR id=?) ORDER BY updated DESC LIMIT 20""",
                (device, key, key),
            )
        ],
    }


async def listing(args, ctx):
    with automations.connection(transaction=True) as db:
        notifications.schema(db)
        return inspect(db, ctx.device.id, args.get("id"))


def modify(db, args, owner, now):
    action = args["action"]
    if action == "travel":
        return {"changed": change_zone(db, args["zone"], now, now), "zone": str(zone_for(db))}
    if action in ("repeat", "replace", "pause", "resume", "delete"):
        return rule_edit(db, args, owner, now)
    if action in ("complete", "decline", "defer", "discuss"):
        from . import invitations

        return invitations.decision(
            db, args["id"], owner, action, now, scheduled_time(args, now) if action == "defer" else None
        )
    key = args.get("id")
    if action in ("cancel", "move", "update", "done"):
        old = db.execute(
            """SELECT r.*, d.interaction,d.follow_minutes,d.handler,d.condition FROM personal_reminders r
            LEFT JOIN event_details d USING(id) WHERE r.id=?""",
            (key,),
        ).fetchone()
        if old and old["interaction"]:
            raise ValueError("Defer or decline the invitation on the receiving device")
        if not old or not automations.cancel(db, reminder_id=key, status="dismissed"):
            if old:
                raise ValueError(f"This occurrence is {old['status']}. Only pending occurrences can be edited or canceled.")
            raise ValueError("Occurrence ID not found. Use the event ID from inspect_schedule.")
        if action in ("cancel", "done"):
            return {"id": key, "status": "dismissed"}
        spec = {k: args.get(k, old[k]) for k in ("title", "body", "mode")}
        spec.update(
            # A tentative move of a check-in still reassesses with its full evidence.
            handler=(old["handler"] if (old["handler"] or "").startswith("pass:")
                     and args.get("handler", "reason") == "reason"
                     else args.get("handler", old["handler"] or "notify")),
            follow_minutes=args.get("follow_minutes", old["follow_minutes"] or 0),
        )
        db.execute("DELETE FROM notifications WHERE event=? AND status='cancelled'", (key,))
        db.execute("UPDATE personal_reminders SET rule_id=NULL,status='cancelled' WHERE id=?", (key,))
        db.execute("DELETE FROM event_details WHERE id=?", (key,))
        spec = content(spec)
    else:
        key = None
        spec = content(args)
    condition = args.get("condition")
    if action == "update" and old["condition"] and not condition:
        condition = old["condition"]
    if condition == "job_succeeded":
        from . import devices, jobs

        with jobs.transaction(write=False) as source:
            job = source.execute(
                "SELECT * FROM jobs WHERE id=? AND device=?", (args["job_id"], owner)
            ).fetchone()
            device = devices.get_active(owner)
            if not job or not device or not device.allows(job["scope"]) or job["status"] in jobs.FINAL:
                raise ValueError("Choose an active job on this device")
        condition = "job:" + args["job_id"]
    has_expiry = "expires" in args or "expires_after_minutes" in args
    if condition and not has_expiry and action != "update":
        raise ValueError("A condition needs an expiry")
    if args.get("expires", "").strip() and "expires_after_minutes" in args:
        raise ValueError("Choose either an expiry time or an expiry duration")
    preserving_time = action == "update" and not ({"at", "delay_minutes"} & args.keys())
    if preserving_time:
        due = max(now, old["due"])
    else:
        due = scheduled_time(args, now, default=None if action == "move" else now)
    if "expires_after_minutes" in args:
        expires = due + args["expires_after_minutes"] * 60
    elif "expires" in args:
        expires = when(args["expires"])
    elif preserving_time:
        expires = old["expires"]
    else:
        expires = due + lifetime(spec)
    key = create(db, spec, owner, now, due, expires, condition=condition, key=key)
    if action in ("move", "update"):
        db.execute("UPDATE event_details SET manual=1 WHERE id=?", (key,))
    if action == "push" or (action == "update" and old["status"] == "queued"):
        if condition or spec["handler"] != "notify":
            raise ValueError("Push accepts direct notifications only")
        db.execute(
            """INSERT INTO notifications(event,day,created,expires,status)
            SELECT id,local_day,?,expires,'queued' FROM personal_reminders WHERE id=?""",
            (now, key),
        )
        db.execute("UPDATE personal_reminders SET status='queued' WHERE id=?", (key,))
    zone = zone_for(db)
    return {
        "id": key,
        "at": datetime.fromtimestamp(due, zone).isoformat(),
        "zone": str(zone),
        "handler": spec["handler"],
    }


async def change(args, ctx):
    from . import audit

    try:
        if args.get("condition") == "arrive_home" and not ctx.device.allows("location.read"):
            raise ValueError("Location scope required")
        with store.file_lock(store.path(automations.PATH)), automations.connection(transaction=True) as db:
            notifications.schema(db)
            try:
                result = modify(db, args, ctx.device.id, time.time())
                if args["action"] == "discuss":
                    db.execute("UPDATE invitations SET thread=? WHERE id=?", (ctx.session_id, args["id"]))
                if "zone" in result:
                    result["home_fallback"] = not db.execute(
                        "SELECT 1 FROM travel_zone WHERE zone IS NOT NULL"
                    ).fetchone()
            except KeyError as exc:
                raise ValueError(f"Missing {exc.args[0]}") from exc
    except ValueError as exc:
        return {"ok": False, "status": "schedule_rejected", "error": str(exc)}
    audit.operation(
        "schedule_change", action=args["action"], device=ctx.device.id, event=result.get("id")
    )
    return result
