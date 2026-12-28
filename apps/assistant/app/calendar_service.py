"""Private gateway-to-engine RPC for iCloud operations."""

import asyncio
import json
import logging
import os
import socket
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, timedelta, timezone

from . import calendar_events, nova_config, store

SOCKET_PATH = "calendar/engine.sock"
TIMEOUT = 60
LOG = logging.getLogger("nova.calendar")


def search(args, username, password):
    title = args["title"].strip()
    if not title or len(title) > 200:
        raise ValueError("Provide an event title or a distinctive part of its title.")
    from . import automations, migrations, schedule

    zone = nova_config.zone()
    if migrations.active():
        with automations.connection() as db:
            zone = schedule.zone_for(db)
    now = datetime.now(zone)
    first = (
        date.fromisoformat(args["start_date"]) if args.get("start_date") else now.date()
    )
    last = (
        date.fromisoformat(args["through_date"]) + timedelta(days=1)
        if args.get("through_date")
        else first + timedelta(days=90)
    )
    if not 0 < (last - first).days <= 366:
        raise ValueError("Use a search window of 1 to 366 days.")
    data = calendar_events.fetch(
        username, password, now, first=first, last=last, title=title
    )
    events = data["events"]
    return {
        "status": "ok",
        "from": first.isoformat(),
        "through": (last - timedelta(days=1)).isoformat(),
        "events": events[:30],
        "truncated": len(events) > 30,
    }


def event_bounds(args):
    start, end = args["start"], args["end"]
    if len(start) == len(end) == 10:
        begins, finishes = date.fromisoformat(start), date.fromisoformat(end)
    else:
        begins, finishes = datetime.fromisoformat(start), datetime.fromisoformat(end)
        if begins.utcoffset() is None or finishes.utcoffset() is None:
            raise ValueError("Timed events need timezone offsets on both times.")
        begins, finishes = (
            begins.astimezone(timezone.utc),
            finishes.astimezone(timezone.utc),
        )
    if finishes <= begins:
        raise ValueError("The event end must be later than its start.")
    return begins, finishes


def revise_event(client, calendar, args, operation):
    """Resolve the exact approved slot again and conditionally mutate one plain event."""
    from urllib.parse import urlsplit

    from icalendar import Calendar

    start, end = event_bounds(args)
    zone = nova_config.zone()
    begins = calendar_events.event_time(start, zone)
    finishes = calendar_events.event_time(end, zone)
    if finishes - begins > timedelta(days=31):
        raise ValueError("Unsupported event duration")
    candidates = calendar.search(
        start=begins, end=finishes, event=True, expand=False, summary=args["title"]
    )
    conflict = {
        "ok": False,
        "status": "conflict",
        "error": "Search again or use Calendar for this event.",
    }
    if len(candidates) != 1:
        return conflict
    url = str(candidates[0].url)
    target = urlsplit(url)
    if (
        target.scheme != "https"
        or not (target.hostname or "").endswith(".icloud.com")
        or not url.startswith(str(calendar.url).rstrip("/") + "/")
    ):
        return conflict
    current = client.request(url)
    etag = current.headers.get("ETag")
    if (
        current.status != 200
        or not etag
        or not etag.startswith('"')
        or not etag.endswith('"')
    ):
        return conflict
    doc = Calendar.from_ical(current.raw)
    events = doc.walk("VEVENT")
    if len(events) != 1:
        return conflict
    item = events[0]
    if any(
        k in item
        for k in (
            "RRULE",
            "RDATE",
            "EXDATE",
            "RECURRENCE-ID",
            "ATTENDEE",
            "ORGANIZER",
            "DURATION",
        )
    ):
        return conflict
    if (
        str(item.get("SUMMARY")) != args["title"]
        or str(item.get("STATUS")) == "CANCELLED"
        or item.decoded("DTSTART") != start
        or item.decoded("DTEND") != end
    ):
        return conflict
    from .calendar_changes import submit

    uid = str(item.get("UID") or url)
    headers = {"If-Match": etag}
    if operation == "cancel":
        response = submit(
            calendar,
            uid,
            "DELETE",
            etag,
            lambda: client.request(url, method="DELETE", headers=headers),
        )
    else:
        new_start, new_end = event_bounds(
            {"start": args["new_start"], "end": args["new_end"]}
        )
        for key, value in (
            ("SUMMARY", args["new_title"]),
            ("DTSTART", new_start),
            ("DTEND", new_end),
            ("DTSTAMP", datetime.now(timezone.utc)),
            ("SEQUENCE", int(item.get("SEQUENCE", 0)) + 1),
        ):
            item.pop(key, None)
            item.add(key, value)
        headers["Content-Type"] = "text/calendar; charset=utf-8"
        response = submit(
            calendar,
            uid,
            "PUT",
            etag,
            lambda: client.request(
                url, method="PUT", body=doc.to_ical().decode(), headers=headers
            ),
        )
    if response.status in (409, 412):
        return conflict
    if response.status not in (200, 204):
        return {"ok": False, "status": "unknown"}
    return {"status": "cancelled" if operation == "cancel" else "edited"}


def calendars_or_create(operation, args, username, password):
    from caldav import DAVClient

    with DAVClient(
        url=calendar_events.ICLOUD_URL, username=username, password=password, timeout=12
    ) as client:
        calendars = client.principal().calendars()
        names = sorted(str(cal.name) for cal in calendars if cal.name)
        if operation == "list":
            return {"status": "ok", "calendars": names}
        from . import calendar_batch

        if operation == "undo":
            return calendar_batch.undo(client, calendars, args)
        if operation != "batch":
            raise ValueError("Invalid operation")
        return calendar_batch.execute(client, calendars, args)


@asynccontextmanager
async def serve():
    username = os.getenv("ICLOUD_CALDAV_USERNAME")
    password = os.getenv("ICLOUD_CALDAV_APP_PASSWORD")
    if not username or not password:
        yield
        return
    logging.getLogger("caldav").setLevel(logging.CRITICAL + 1)
    lock = asyncio.Lock()

    async def recover():
        from . import calendar_batch, migrations

        if not migrations.active():
            return
        async with lock:
            try:
                await asyncio.to_thread(
                    calendar_batch.reconcile_interrupted, username, password
                )
            except Exception as exc:
                LOG.warning("Calendar recovery deferred (%s)", type(exc).__name__)

    await recover()

    async def handle(reader, writer):
        operation = None
        try:
            request = json.loads(await asyncio.wait_for(reader.readline(), 5))
            operation, args = request["operation"], request["args"]
            if operation not in {
                "search",
                "list",
                "batch",
                "undo",
            }:
                raise ValueError("Unknown calendar operation.")
            if lock.locked():
                result = {
                    "status": "busy",
                    "ok": False,
                    "error": "Another calendar request is running.",
                }
            else:
                async with lock:
                    if operation == "search":
                        result = await asyncio.to_thread(
                            search, args, username, password
                        )
                    else:
                        result = await asyncio.to_thread(
                            calendars_or_create, operation, args, username, password
                        )
                        if result.get("status") in (
                            "created",
                            "edited",
                            "cancelled",
                            "partial",
                            "undone",
                        ):
                            calendar_events.changed.set()
        except ValueError:
            # Validation errors may also originate in the CalDAV library.
            result = {
                "status": "invalid_request",
                "ok": False,
                "error": "Check the calendar name, date range, or start and end times.",
            }
        except Exception as exc:
            LOG.warning("Calendar request failed (%s)", type(exc).__name__)
            result = {
                "status": "unknown"
                if operation in {"batch", "undo"}
                else "unavailable",
                "ok": False,
            }
        if operation in ("batch", "undo") and result.get("status") in (
            "unknown",
            "partial",
        ):
            await recover()
            calendar_events.changed.set()
        try:
            writer.write(json.dumps(result).encode() + b"\n")
            await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    path = store.path(SOCKET_PATH)
    if path.is_socket():
        path.unlink()
    with socket.socket(socket.AF_UNIX) as sock:
        sock.bind(str(path))
        path.chmod(0o600)
        sock.listen()
        server = await asyncio.start_unix_server(handle, sock=sock)
        try:
            async with server:
                yield
        finally:
            path.unlink(missing_ok=True)


async def _call(operation, args):
    writer = None
    try:
        async with asyncio.timeout(TIMEOUT):
            reader, writer = await asyncio.open_unix_connection(
                str(store.data_dir() / SOCKET_PATH), limit=256 * 1024
            )
            writer.write(
                json.dumps({"operation": operation, "args": args}).encode() + b"\n"
            )
            await writer.drain()
            return json.loads(await reader.readline())
    except (OSError, TimeoutError, ValueError):
        return {
            "status": "unknown"
            if operation in {"batch", "undo"} and writer
            else "unavailable",
            "ok": False,
        }
    finally:
        if writer:
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()


async def search_events(args, ctx):
    return await _call("search", args)


async def list_calendars(args, ctx):
    return await _call("list", args)


async def direct(args, ctx):
    from . import calendar_drafts

    try:
        return await calendar_drafts.handle(args, ctx, _call)
    except (ValueError, KeyError):
        return {"ok": False, "error": "Check the event details and time zone"}
