"""Local projection of CalDAV instances and conservative free-time calculations."""

import time
from datetime import datetime
from hashlib import sha256

from . import automations, calendar_events, notifications, schedule, wake


def identity(calendar, uid, instance):
    return sha256(f"{calendar}\x00{uid}\x00{instance}".encode()).hexdigest()[:32]


def stamp(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Include timezone offset")
    return parsed.timestamp()


def reconcile(snapshot):
    lower, upper = stamp(snapshot["start"]), stamp(snapshot["end"])
    observed = stamp(snapshot["updated_at"])
    with automations.connection(transaction=True) as db:
        previous = db.execute(
            "SELECT refreshed FROM calendar_sync WHERE calendar='snapshot'"
        ).fetchone()
        if previous and previous[0] >= observed:
            return
        notifications.schema(db)
        current = {
            r["id"]: r
            for r in db.execute(
                """SELECT * FROM commitments
            WHERE starts>=? AND starts<? AND status IN ('planned','missing')""",
                (lower, upper),
            )
        }
        for event in snapshot["events"]:
            key = event["id"]
            current.pop(key, None)
            old = db.execute("SELECT * FROM commitments WHERE id=?", (key,)).fetchone()
            start, end = stamp(event["start"]), stamp(event["end"])
            db.execute(
                """INSERT INTO commitments VALUES(?,?,?,?,?,?,?,?,1,'planned',?)
              ON CONFLICT(id) DO UPDATE SET starts=excluded.starts,ends=excluded.ends,
              title=excluded.title,location=excluded.location,revision=revision+CASE WHEN
              status='missing' AND starts=excluded.starts AND ends=excluded.ends AND
              title=excluded.title AND location IS excluded.location AND etag IS excluded.etag
              THEN 0 ELSE 1 END,status='planned',
              etag=excluded.etag WHERE starts<>excluded.starts OR ends<>excluded.ends OR
              title<>excluded.title OR location IS NOT excluded.location OR status<>'planned' OR etag IS NOT excluded.etag""",
                (
                    key,
                    event["calendar_id"],
                    event["uid"],
                    event["instance"],
                    start,
                    end,
                    event["title"],
                    event.get("location"),
                    event.get("etag"),
                ),
            )
            if old and old["starts"] != start:
                reconcile_links(db, key, start - old["starts"], observed)
        for key, old in current.items():
            status = "missing"
            if key in snapshot.get("cancelled", []):
                wake.cancellation(db, old)
                status = "cancelled"
                reconcile_links(db, key, None, observed)
            elif old["status"] == "missing":
                continue
            db.execute(
                "UPDATE commitments SET status=?,revision=revision+? WHERE id=?",
                (status, int(status == "cancelled"), key),
            )
        db.execute(
            "INSERT OR REPLACE INTO calendar_sync VALUES('snapshot',?,?)",
            (snapshot["end"], observed),
        )


def reconcile_links(db, key, delta, now):
    rows = db.execute(
        """SELECT r.*,d.owner,d.manual FROM reminder_links l JOIN personal_reminders r
         ON l.event=r.id JOIN event_details d ON d.id=r.id
         WHERE l.commitment=? AND r.status IN ('queued','scheduled')""",
        (key,),
    ).fetchall()
    for row in rows:
        if row["manual"]:
            continue
        if delta is None or row["due"] + delta <= now:
            automations.cancel(db, reminder_id=row["id"])
        else:
            automations.cancel(db, reminder_id=row["id"])
            db.execute(
                "DELETE FROM notifications WHERE event=? AND status='cancelled'",
                (row["id"],),
            )
            db.execute(
                """UPDATE personal_reminders SET due=due+?,expires=expires+?,status='scheduled',
                local_day=? WHERE id=?""",
                (
                    delta,
                    delta,
                    datetime.fromtimestamp(row["due"] + delta, schedule.zone_for(db))
                    .date()
                    .isoformat(),
                    row["id"],
                ),
            )
            db.execute(
                "UPDATE event_details SET revision=revision+1 WHERE id=?", (row["id"],)
            )


def windows(start, end, busy, minutes, prep, travel):
    cursor = start
    duration = minutes * 60
    before = (prep + travel) * 60
    after = travel * 60
    result = []
    for left, right in sorted(busy) + [(end, end)]:
        if right <= start:
            continue
        latest = min(left, end) - after
        if latest - cursor - before >= duration:
            result.append((cursor + before, latest))
        cursor = max(cursor, right)
        if cursor >= end:
            break
    return result


async def find(args, ctx):
    if not ctx.device.allows("calendar.read"):
        return {"ok": False, "error": "Calendar access required"}
    snapshot = calendar_events.snapshot()
    if not snapshot or time.time() - stamp(snapshot["updated_at"]) > 1800:
        return {"ok": False, "error": "Calendar needs a fresh sync"}
    start, end = stamp(args["start"]), stamp(args["end"])
    if not stamp(snapshot["start"]) <= start < end <= stamp(snapshot["end"]):
        return {"ok": False, "error": "Outside current calendar coverage"}
    busy = [(stamp(e["start"]), stamp(e["end"])) for e in snapshot["events"]]
    with automations.connection() as db:
        zone = schedule.zone_for(db)
        if db.execute(
            "SELECT 1 FROM commitments WHERE status='missing' AND starts<? AND ends>? LIMIT 1",
            (end, start),
        ).fetchone():
            return {"ok": False, "error": "Unconfirmed calendar change in this window"}
        if args.get("after"):
            parent = db.execute(
                "SELECT ends FROM commitments WHERE id=? AND status='planned'",
                (args["after"],),
            ).fetchone()
            if not parent:
                return {"ok": False, "error": "Unknown prerequisite"}
            start = max(start, parent[0])
    choices = windows(start, end, busy, args["minutes"], args["prep"], args["travel"])
    return {
        "options": [
            [datetime.fromtimestamp(t, zone).isoformat() for t in pair]
            for pair in choices[:20]
        ],
        "calendar_updated": snapshot["updated_at"],
    }


def confirmed_cancel(calendar_id, uid, instance, series):
    with automations.connection(transaction=True) as db:
        notifications.schema(db)
        events = db.execute(
            """SELECT * FROM commitments WHERE calendar=? AND uid=?
            AND (instance=? OR ?) AND status IN ('planned','missing')""",
            (calendar_id, uid, instance, series),
        ).fetchall()
        for event in events:
            wake.cancellation(db, event)
            reconcile_links(db, event["id"], None, time.time())
            db.execute(
                "UPDATE commitments SET status='cancelled',revision=revision+1 WHERE id=?",
                (event["id"],),
            )
