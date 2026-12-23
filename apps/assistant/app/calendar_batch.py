"""Engine-only conditional CalDAV writes, linked events and recovery."""

import json
import re
import time
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid4, uuid5
from zoneinfo import ZoneInfo

import recurring_ical_events
from icalendar import Calendar, Event

from . import action_history, automations, availability, calendar_events
from . import calendar_changes as changes
from .calendar_service import event_bounds


def failure(reason):
    return {"ok": False, "status": "conflict", "error": reason}


def strong(response):
    tag = response.headers.get("ETag", "")
    if response.status != 200 or not re.fullmatch('"[^"]+"', tag):
        raise ValueError("Missing version")
    return tag


def new_event(cal, args, title, start, end, role, parent=None):
    doc = Calendar()
    doc.add("prodid", "-//NOVA//Calendar//EN")
    doc.add("version", "2.0")
    item = Event()
    uid = str(
        uuid5(
            NAMESPACE_URL,
            json.dumps(
                [str(cal.url), title, start.isoformat(), end.isoformat(), parent]
            ),
        )
    )
    for field, value in (
        ("uid", uid),
        ("summary", title),
        ("dtstamp", datetime.now(UTC)),
        ("dtstart", start),
        ("dtend", end),
    ):
        item.add(field, value)
    if parent:
        item.add("related-to", parent)
    elif args.get("location"):
        item.add("location", args["location"])
    if args.get("frequency"):
        item.add(
            "rrule",
            {"freq": args["frequency"].upper(), "interval": args.get("interval", 1)},
        )
    doc.add_component(item)
    return {
        "uid": uid,
        "url": str(cal.url).rstrip("/") + "/" + uid + ".ics",
        "before": None,
        "after": doc.to_ical().decode(),
        "role": role,
        "parent": parent,
        "etag": None,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }


def blocks(cal, args, zone):
    start, end = event_bounds(args)
    if isinstance(start, datetime):
        start, end = start.astimezone(zone), end.astimezone(zone)
    elif args.get("prep_minutes") or args.get("travel_minutes"):
        raise ValueError("A time is required")
    main = new_event(cal, args, args["title"], start, end, "main")
    result = [main]

    def linked(role, minutes, anchor, direction):
        other = datetime.fromtimestamp(
            anchor.timestamp() + direction * minutes * 60, zone
        )
        left, right = sorted([anchor, other], key=lambda dt: dt.timestamp())
        result.append(
            new_event(
                cal, args, role + " · " + args["title"], left, right, role, main["uid"]
            )
        )
        return other

    travel = args.get("travel_minutes", 0)
    if travel:
        linked("Return travel", travel, end, 1)
        start = linked("Travel", travel, start, -1)
    if args.get("prep_minutes"):
        linked("Prep", args["prep_minutes"], start, -1)
    return result


def revise(client, cal, args, zone):
    op = args["operation"]
    args["scope"] = "series" if args.get("series") else "single"
    main = changes.change(client, cal, args, op, event_bounds, prepare=True)
    if "url" not in main:
        raise ValueError("Refresh the event")
    main.update(
        role="main",
        start=args.get("new_start", args["start"]),
        end=args.get("new_end", args["end"]),
    )
    result = [main]
    key = changes.calendar_key(cal)
    with automations.connection() as db:
        children = db.execute(
            "SELECT * FROM calendar_parts WHERE calendar=? AND parent=?",
            (key, args["uid"]),
        ).fetchall()
        own = db.execute(
            "SELECT * FROM calendar_parts WHERE calendar=? AND uid=?",
            (key, args["uid"]),
        ).fetchone()
    if own:
        main["prior"] = dict(own)
    for row in children:
        if row["etag"] is None:
            continue
        child = dict(row)
        child.update(calendar=args["calendar"], scope=args["scope"])
        recurring = bool(args.get("instance")) and not args.get("series")
        if recurring:
            offset = datetime.fromisoformat(args["instance"]) - datetime.fromisoformat(
                args["start"]
            )
            master = Calendar.from_ical(main["before"]).walk("VEVENT")[0]
            anchor = "end" if row["role"] == "Return travel" else "start"
            shift = datetime.fromisoformat(args[anchor]).astimezone(zone).replace(
                tzinfo=None
            ) - getattr(master, anchor).astimezone(zone).replace(tzinfo=None)
            for k in ("start", "end"):
                child[k] = (
                    datetime.fromisoformat(row[k]).astimezone(zone) + shift
                ).isoformat()
            child["instance"] = (
                datetime.fromisoformat(child["start"]) + offset
            ).isoformat()
        child["title"] = row["role"] + " · " + args["title"]
        if op == "edit":
            anchor = "end" if row["role"] == "Return travel" else "start"
            delta = datetime.fromisoformat(
                args["new_" + anchor]
            ) - datetime.fromisoformat(args[anchor])
            child.update(new_title=row["role"] + " · " + args["new_title"])
            for k in ("start", "end"):
                child["new_" + k] = (
                    (datetime.fromisoformat(child[k]) + delta)
                    .astimezone(zone)
                    .isoformat()
                )
        part = changes.change(client, cal, child, op, event_bounds, prepare=True)
        if "url" not in part:
            raise ValueError("Linked event changed independently")
        part.update(
            prior=dict(row),
            parent=args["uid"],
            role=row["role"],
            instance=child.get("instance", ""),
            start=child.get("new_start", child["start"]),
            end=child.get("new_end", child["end"]),
        )
        result.append(part)
    return result


def overlaps(calendars, cal, parts, zone, args):
    windows = []
    for part in parts:
        left, right = event_bounds(part)
        windows.append(
            (
                calendar_events.event_time(left, zone),
                calendar_events.event_time(right, zone),
            )
        )
    lower = min(x for x, y in windows)
    upper = max(y for x, y in windows)
    if upper - lower > timedelta(days=31):
        raise ValueError("Window too long")
    if args.get("frequency") or args.get("series"):
        # Preflight the first month, without expanding an unbounded series.
        upper = lower + timedelta(days=31)
        for part in parts:
            doc = Calendar.from_ical(part["after"])
            for occurrence in recurring_ical_events.of(doc).between(lower, upper):
                windows.append(
                    (
                        calendar_events.event_time(occurrence.start, zone),
                        calendar_events.event_time(occurrence.end, zone),
                    )
                )
    conflicts = []
    for source in calendars:
        for resource in source.search(start=lower, end=upper, event=True, expand=True):
            item = resource.get_icalendar_component()
            if (
                str(item.get("STATUS", "")).upper() == "CANCELLED"
                or str(item.get("TRANSP", "")).upper() == "TRANSPARENT"
            ):
                continue
            uid = str(item.get("UID"))
            rid = item.get("RECURRENCE-ID")
            if (
                source is cal
                and args["operation"] == "edit"
                and any(
                    p["uid"] == uid
                    and (
                        args.get("series")
                        or not rid
                        or rid.dt.isoformat()
                        == p.get("instance", args.get("instance", ""))
                    )
                    for p in parts
                )
            ):
                continue
            a, b = (
                calendar_events.event_time(item.start, zone),
                calendar_events.event_time(item.end, zone),
            )
            if any(a < right and b > left for left, right in windows):
                conflicts.append(
                    (
                        changes.calendar_key(source),
                        uid,
                        a.isoformat(),
                        b.isoformat(),
                        str(item.get("SUMMARY", "Busy"))[:120],
                    )
                )
    if conflicts:
        digest = sha256(json.dumps(sorted(conflicts)).encode()).hexdigest()
        if digest != args.get("_override"):
            first = conflicts[0]
            return {
                "ok": False,
                "status": "overlap",
                "fingerprint": digest,
                "question": f"Overlaps {first[4]} from {first[2]} to {first[3]}. Schedule anyway or pick another time?",
            }


def write(client, part):
    headers = {"If-Match": part["etag"]} if part["etag"] else {"If-None-Match": "*"}
    if part["after"] is None:
        part.pop("version", None)
        response = client.request(part["url"], method="DELETE", headers=headers)
    else:
        headers["Content-Type"] = "text/calendar; charset=utf-8"
        response = client.request(
            part["url"], method="PUT", headers=headers, body=part["after"]
        )
    if response.status in (409, 412):
        return "conflict"
    if response.status not in (200, 201, 204):
        return "unknown"
    if part["after"] is not None:
        tag = response.headers.get("ETag", "")
        if not re.fullmatch('"[^"]+"', tag):
            current = client.request(part["url"])
            tag = strong(current)
            if (
                Calendar.from_ical(current.raw).to_ical()
                != Calendar.from_ical(part["after"]).to_ical()
            ):
                return "unknown"
        part["version"] = tag
    return "saved"


def apply_links(db, key, part, reverse):
    prior = part.get("prior")
    if reverse:
        if not prior:
            db.execute(
                "DELETE FROM calendar_parts WHERE calendar=? AND uid=?",
                (key, part["uid"]),
            )
            return
        part = dict(prior, version=part.get("version"))
    if not reverse and part.get("remove"):
        db.execute(
            "DELETE FROM calendar_parts WHERE calendar=? AND uid=?", (key, part["uid"])
        )
        return
    if part.get("parent"):
        if part.get("instance") and prior:
            part = dict(prior, version=part.get("version"))
        db.execute(
            "INSERT OR REPLACE INTO calendar_parts VALUES(?,?,?,?,?,?,?)",
            (
                key,
                part["parent"],
                part["uid"],
                part["role"],
                part["start"],
                part["end"],
                part.get("version"),
            ),
        )
    elif prior:
        db.execute(
            "UPDATE calendar_parts SET etag=NULL WHERE calendar=? AND uid=?",
            (key, part["uid"]),
        )


def resolve_source(calendars, key):
    return next(
        (
            c
            for c in calendars
            if changes.calendar_key(c) == key and changes.selected(c)
        ),
        None,
    )


def restored_versions(db, device, reverse, parts):
    """Only reconnect history when undo restored the exact predecessor version."""
    for row in db.execute(
        """SELECT id,payload FROM action_history WHERE device=? AND state='available'
              AND id!=? AND created>? ORDER BY created DESC LIMIT 30""",
        (device, reverse, time.time() - action_history.RETENTION),
    ).fetchall():
        data = json.loads(row["payload"])
        changed = False
        for old in data.get("parts", []):
            for part in parts:
                if (
                    part["after"]
                    and part.get("previous_etag")
                    and old["url"] == part["url"]
                    and old.get("version") == part["previous_etag"]
                    and old["after"] == part["after"]
                ):
                    old["version"] = part["version"]
                    changed = True
        if changed:
            db.execute(
                "UPDATE action_history SET payload=? WHERE id=?",
                (json.dumps(data), row["id"]),
            )


def commit(client, cal, args, parts, reverse=None, calendars=None):
    key = changes.calendar_key(cal)
    batch = args["batch"]
    with automations.connection(transaction=True) as db:
        prior = db.execute(
            "SELECT * FROM calendar_batches WHERE id=?", (batch,)
        ).fetchone()
        if prior:
            return (
                json.loads(prior["result"])
                if prior["result"]
                else failure("Operation in progress")
            )
        payload = {
            "calendar": key,
            "parts": parts,
            "reverse": reverse,
            "operation": args.get("operation", "undo"),
            "title": args.get("title", "Calendar"),
        }
        db.execute(
            "INSERT INTO calendar_batches VALUES(?,?,?,'running',?,NULL)",
            (batch, args["device"], time.time(), json.dumps(payload)),
        )
    saved = []
    status = "saved"
    for part in parts:
        try:
            source = resolve_source(calendars or [cal], part.get("calendar", key))
            if not source or not changes.is_calendar_resource(source, part["url"]):
                raise ValueError("Invalid resource")
            status = write(client, part)
        except Exception:
            status = "unknown"
        if status != "saved":
            break
        part["saved"] = True
        saved.append(part)
        with automations.connection(transaction=True) as db:
            apply_links(db, part.get("calendar", key), part, reverse)
            db.execute(
                "UPDATE calendar_batches SET request=? WHERE id=?",
                (json.dumps(payload), batch),
            )
    if status == "saved":
        outcome = (
            "undone"
            if reverse
            else {"create": "created", "edit": "edited", "cancel": "cancelled"}[
                args["operation"]
            ]
        )
    else:
        outcome = "partial" if saved else status
    result = {
        "status": outcome,
        "ok": status == "saved",
        "calendar": str(cal.name),
        "completed": [{k: p[k] for k in ("role", "start", "end")} for p in saved],
    }
    if status != "saved":
        result.update(
            error=f"{part['role']}: {status}. Check the calendar before retrying."
        )
    with automations.connection(transaction=True) as db:
        if reverse and (saved or status == "unknown"):
            if outcome == "undone":
                restored_versions(db, args["device"], reverse, saved)
            db.execute(
                "UPDATE action_history SET state=? WHERE id=?", (outcome, reverse)
            )
        elif saved:
            action_history.save(
                db,
                args["device"],
                {"calendar.write"},
                args["operation"].capitalize() + " " + args["title"],
                {"calendar": key, "parts": saved},
                batch,
            )
        db.execute(
            "UPDATE calendar_batches SET state=?,result=? WHERE id=?",
            (outcome, json.dumps(result), batch),
        )
    return result


def execute(client, calendars, args):
    matches = [
        c
        for c in calendars
        if str(c.name).casefold() == args["calendar"].casefold() and changes.selected(c)
    ]
    if len(matches) != 1:
        return failure("Choose a unique enabled event calendar")
    cal = matches[0]
    zone = ZoneInfo(args["zone"])
    if args["operation"] == "create":
        parts = blocks(cal, args, zone)
    else:
        try:
            parts = revise(client, cal, args, zone)
        except ValueError:
            return failure(
                "Refresh the original event and linked blocks before changing them"
            )
    if args["operation"] != "cancel" and (
        args["operation"] == "create"
        or args["new_start"] != args["start"]
        or args["new_end"] != args["end"]
    ):
        overlap = overlaps(calendars, cal, parts, zone, args)
        if overlap:
            return overlap
    if (
        args.get("new_calendar")
        and args["new_calendar"].casefold() != str(cal.name).casefold()
    ):
        targets = [
            c
            for c in calendars
            if changes.selected(c)
            and str(c.name).casefold() == args["new_calendar"].casefold()
        ]
        if (
            len(targets) != 1
            or args["operation"] != "edit"
            or args.get("instance")
            and not args.get("series")
        ):
            return failure(
                "Choose a selected calendar and a standalone event or complete series"
            )
        target = targets[0]
        # Copy first. Never remove the source until every destination has been verified.
        copies = []
        for part in parts:
            dest = (
                str(target.url).rstrip("/")
                + "/"
                + sha256(part["uid"].encode()).hexdigest()
                + ".ics"
            )
            copies.append(
                dict(
                    part,
                    url=dest,
                    before=None,
                    etag=None,
                    prior=None,
                    calendar=changes.calendar_key(target),
                )
            )
            part.update(after=None, remove=True)
        parts = copies + parts
    result = commit(client, cal, args, parts, calendars=calendars)
    if result["ok"] and args.get("new_calendar"):
        result["calendar"] = args["new_calendar"]
    if args["operation"] == "cancel":
        for part in parts[: len(result["completed"])]:
            availability.confirmed_cancel(
                changes.calendar_key(cal),
                part["uid"],
                part.get("instance", args.get("instance", "")),
                args.get("series", False),
            )
    return result


def undo(client, calendars, args):
    with automations.connection() as db:
        row = db.execute(
            """SELECT payload FROM action_history WHERE device=? AND id=?
            AND state='available' AND created>?""",
            (args["device"], args["id"], time.time() - action_history.RETENTION),
        ).fetchone()
    if not row:
        return failure("Undo unavailable")
    data = json.loads(row[0])
    cal = next(
        (
            c
            for c in calendars
            if changes.calendar_key(c) == data["calendar"] and changes.selected(c)
        ),
        None,
    )
    if not cal:
        return failure("Calendar unavailable")
    inverse = []
    for part in reversed(data["parts"]):
        source = resolve_source(calendars, part.get("calendar", data["calendar"]))
        if not source or not changes.is_calendar_resource(source, part["url"]):
            return failure("Invalid resource")
        current = client.request(part["url"])
        if part["after"] is None:
            if current.status != 404:
                return failure("The event was restored or changed elsewhere")
        elif current.status != 200 or strong(current) != part["version"]:
            return failure("Calendar changed since this action")
        inverse.append(
            dict(
                part,
                previous_etag=part["etag"],
                before=part["after"],
                after=part["before"],
                etag=part.get("version"),
                saved=False,
            )
        )
    return commit(
        client,
        cal,
        dict(args, batch=uuid4().hex),
        inverse,
        reverse=args["id"],
        calendars=calendars,
    )


def reconcile_interrupted(username, password):
    """Read back uncertain submissions. Never repeat an external write during recovery."""
    from caldav import DAVClient

    from . import devices

    with automations.connection() as db:
        batches = db.execute("""SELECT * FROM calendar_batches WHERE state IN ('running','unknown','partial')
                            ORDER BY created LIMIT 20""").fetchall()
    if not batches:
        return
    with DAVClient(
        url=calendar_events.ICLOUD_URL, username=username, password=password, timeout=12
    ) as client:
        calendars = client.principal().calendars()
        for batch in batches:
            owner = devices.get_active(batch["device"])
            if not owner or not owner.allows("calendar.write"):
                continue
            payload = json.loads(batch["request"])
            key = payload["calendar"]
            parts = payload["parts"]
            saved = []
            for part in parts:
                source = resolve_source(calendars, part.get("calendar", key))
                if not source or not changes.is_calendar_resource(source, part["url"]):
                    break
                response = client.request(part["url"])
                if part["after"] is None:
                    if response.status != 404:
                        break
                else:
                    if (
                        response.status != 200
                        or Calendar.from_ical(response.raw).to_ical()
                        != Calendar.from_ical(part["after"]).to_ical()
                    ):
                        break
                    part["version"] = strong(response)
                saved.append(part)
            state = "recovered" if len(saved) == len(parts) else "review"
            with automations.connection(transaction=True) as db:
                for part in saved:
                    if not part.get("saved"):
                        apply_links(
                            db, part.get("calendar", key), part, payload["reverse"]
                        )
                if payload["reverse"]:
                    db.execute(
                        "UPDATE action_history SET state=? WHERE id=?",
                        (
                            "undone" if state == "recovered" else "review",
                            payload["reverse"],
                        ),
                    )
                elif saved:
                    snapshot = {"calendar": key, "parts": saved}
                    existing = db.execute(
                        "SELECT state FROM action_history WHERE id=?", (batch["id"],)
                    ).fetchone()
                    if not existing:
                        save_title = (
                            payload["operation"].capitalize() + " " + payload["title"]
                        )
                        action_history.save(
                            db,
                            batch["device"],
                            {"calendar.write"},
                            save_title,
                            snapshot,
                            batch["id"],
                        )
                    elif existing[0] == "available":
                        db.execute(
                            "UPDATE action_history SET payload=? WHERE id=?",
                            (json.dumps(snapshot), batch["id"]),
                        )
                db.execute(
                    "UPDATE calendar_batches SET state=?, result=? WHERE id=?",
                    (
                        state,
                        json.dumps(
                            {
                                "status": state,
                                "completed": len(saved),
                                "total": len(parts),
                            }
                        ),
                        batch["id"],
                    ),
                )
