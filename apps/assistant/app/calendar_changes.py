"""Conditional changes to an explicitly identified CalDAV resource."""

import json
import re
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import urlsplit

from . import store


def calendar_key(calendar):
    return sha256(str(calendar.url).encode()).hexdigest()


def select_calendars(calendars, names):
    """Called during setup with the user's approved display names."""
    selected = {}
    for name in names:
        matches = [c for c in calendars if str(c.name).casefold() == name.casefold()]
        if len(matches) != 1:
            raise ValueError("Each direct calendar must resolve uniquely")
        selected[calendar_key(matches[0])] = str(matches[0].name)
    store.atomic_write(store.path("calendar/direct.json"), json.dumps(selected))


def selected(calendar):
    path = store.path("calendar/direct.json")
    return path.exists() and json.loads(path.read_text()).get(
        calendar_key(calendar)
    ) == str(calendar.name)


def direct_request(args, ctx):
    text = (ctx.user_text or "").casefold().strip()
    verb = (
        "add|schedule|create|put|book"
        if args["operation"] == "create"
        else "move|reschedule|edit|change|update"
    )
    return (
        bool(
            re.match(
                rf"^(?:nova[, ]+)?(?:please |(?:can|could|would) you (?:please )?)?(?:{verb})\b",
                text,
            )
        )
        and args["title"].strip().casefold() in text
        and args["calendar"].strip().casefold() in text
        and not re.search(
            r"\b(?:except|unless|instead|maybe|don't|not|if|every|series|all)\b", text
        )
    )


def update_item(item, args, bounds):
    start, end = bounds({"start": args["new_start"], "end": args["new_end"]})
    if isinstance(start, datetime) != isinstance(item.start, datetime):
        raise ValueError("Keep the existing all-day or timed event type")
    if isinstance(start, datetime) and item.start.tzinfo:
        start, end = (
            start.astimezone(item.start.tzinfo),
            end.astimezone(item.start.tzinfo),
        )
    for key, value in (
        ("DTSTART", start),
        ("DTEND", end),
        ("SUMMARY", args["new_title"]),
    ):
        item.pop(key, None)
        item.add(key, value)
    if "location" in args:
        item.pop("LOCATION", None)
        item.add("LOCATION", args["location"])


def change(client, calendar, args, operation, bounds):
    import recurring_ical_events
    from icalendar import Calendar

    from . import calendar_events, nova_config

    conflict = {
        "ok": False,
        "status": "conflict",
        "error": "Refresh the event and review the change again.",
    }
    start, end = bounds(args)
    zone = nova_config.zone()
    lower, upper = (
        calendar_events.event_time(start, zone),
        calendar_events.event_time(end, zone),
    )
    if (upper - lower).days > 31:
        return conflict
    candidates = calendar.search(start=lower, end=upper, event=True, expand=False)
    matched = []
    for resource in candidates:
        url = str(resource.url)
        target = urlsplit(url)
        if (
            target.scheme != "https"
            or not (target.hostname or "").endswith(".icloud.com")
            or not url.startswith(str(calendar.url).rstrip("/") + "/")
        ):
            return conflict
        if str(resource.get_icalendar_component().get("UID")) == args["uid"]:
            matched.append(url)
    if len(set(matched)) != 1:
        return conflict
    current = client.request(matched[0])
    etag = current.headers.get("ETag", "")
    if (
        current.status != 200
        or not re.fullmatch('"[^"]+"', etag)
        or etag != args.get("etag")
    ):
        return conflict
    doc = Calendar.from_ical(current.raw)
    events = doc.walk("VEVENT")
    masters = [e for e in events if "RECURRENCE-ID" not in e]
    if len(masters) != 1 or any(
        str(e.get("UID")) != args["uid"]
        or any(k in e for k in ("ATTENDEE", "ORGANIZER", "DURATION"))
        for e in events
    ):
        return conflict
    master = masters[0]
    series = args.get("scope") == "series"
    recurring = "RRULE" in master or "RDATE" in master
    item = master
    if recurring and not series:
        occurrences = recurring_ical_events.of(doc).between(lower, upper)
        matches = [
            e
            for e in occurrences
            if e.start == start
            and e.end == end
            and str(e.get("SUMMARY")) == args["title"]
        ]
        if len(matches) != 1:
            return conflict
        occurrence = matches[0]
        rid = (
            occurrence.decoded("RECURRENCE-ID")
            if "RECURRENCE-ID" in occurrence
            else occurrence.start
        )
        if rid.isoformat() != args.get("instance"):
            return conflict
        prior = [
            e
            for e in events
            if "RECURRENCE-ID" in e and e.decoded("RECURRENCE-ID") == rid
        ]
        if len(prior) > 1:
            return conflict
        if prior:
            item = prior[0]
        else:
            item = deepcopy(occurrence)
            for field in ("RRULE", "RDATE", "EXDATE", "RECURRENCE-ID"):
                item.pop(field, None)
            item.add("RECURRENCE-ID", rid)
            doc.add_component(item)
    elif (
        master.start != start
        or master.end != end
        or str(master.get("SUMMARY")) != args["title"]
    ):
        return conflict
    if series and (not recurring or len(events) > 1 and operation == "edit"):
        return conflict
    uid = args["uid"]
    headers = {"If-Match": etag}
    if operation == "cancel" and (series or not recurring):
        response = submit(
            calendar,
            uid,
            "DELETE",
            etag,
            lambda: client.request(matched[0], method="DELETE", headers=headers),
        )
    else:
        if operation == "cancel":
            item.pop("STATUS", None)
            item.add("STATUS", "CANCELLED")
        else:
            update_item(item, args, bounds)
        sequence = int(item.pop("SEQUENCE", 0))
        item.add("SEQUENCE", sequence + 1)
        item.pop("DTSTAMP", None)
        item.add("DTSTAMP", datetime.now(UTC))
        headers["Content-Type"] = "text/calendar; charset=utf-8"
        response = submit(
            calendar,
            uid,
            "PUT",
            etag,
            lambda: client.request(
                matched[0], method="PUT", body=doc.to_ical().decode(), headers=headers
            ),
        )
    if response.status in (409, 412):
        return conflict
    if response.status not in (200, 204):
        return {"ok": False, "status": "unknown"}
    return {"status": "cancelled" if operation == "cancel" else "edited"}


def free_for_request(calendars, target, args, bounds):
    """Refresh the exact interval across calendars immediately before a direct write."""
    from . import calendar_events, nova_config

    editing = args["operation"] == "edit"
    start, end = bounds(
        {"start": args["new_start"], "end": args["new_end"]} if editing else args
    )
    zone = nova_config.zone()
    left, right = (
        calendar_events.event_time(start, zone),
        calendar_events.event_time(end, zone),
    )
    if (right - left).days > 31:
        return False
    for calendar in calendars:
        for resource in calendar.search(start=left, end=right, expand=True, event=True):
            item = resource.get_icalendar_component()
            if (
                str(item.get("STATUS", "")).upper() == "CANCELLED"
                or str(item.get("TRANSP", "")).upper() == "TRANSPARENT"
            ):
                continue
            rid = item.get("RECURRENCE-ID")
            instance = rid.dt.isoformat() if rid else ""
            if (
                editing
                and calendar is target
                and str(item.get("UID")) == args["uid"]
                and instance == args.get("instance", "")
            ):
                continue
            if (
                calendar_events.event_time(item.start, zone) < right
                and calendar_events.event_time(item.end, zone) > left
            ):
                return False
    return True


def submit(calendar, uid, method, version, send):
    """Never replay a write with an unknown outcome after timeout or process loss."""
    import time
    from types import SimpleNamespace

    from . import automations, migrations

    if not migrations.active():
        return send()
    key = sha256(
        json.dumps([calendar_key(calendar), uid, method, version]).encode()
    ).hexdigest()
    with automations.connection(transaction=True) as db:
        if not db.execute(
            "INSERT OR IGNORE INTO calendar_operations VALUES(?,?,?,?)",
            (key, uid, "pending", time.time()),
        ).rowcount:
            return SimpleNamespace(status=409)
    response = send()
    status = getattr(response, "status", None)
    with automations.connection(transaction=True) as db:
        if status == 412:
            db.execute("DELETE FROM calendar_operations WHERE id=?", (key,))
        elif status in (200, 201, 204) or method == "CREATE":
            db.execute(
                "UPDATE calendar_operations SET state='confirmed', updated=? WHERE id=?",
                (time.time(), key),
            )
    return response
