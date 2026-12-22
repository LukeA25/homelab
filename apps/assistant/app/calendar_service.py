"""Private gateway-to-engine RPC for iCloud operations."""

import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, timedelta, timezone
import json
import logging
import os
import socket
from uuid import NAMESPACE_URL, uuid5

from . import calendar_events, store
from . import nova_config

SOCKET_PATH = "calendar/engine.sock"
TIMEOUT = 60
LOG = logging.getLogger("nova.calendar")


def search(args, username, password):
    title = args["title"].strip()
    if not title or len(title) > 200:
        raise ValueError("Provide an event title or a distinctive part of its title.")
    now = datetime.now(nova_config.zone())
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
    from icalendar import Calendar
    from urllib.parse import urlsplit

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


def approved_revision(operation):
    async def handler(args, ctx):
        if not ctx.approval_id:
            raise RuntimeError("Calendar changes require approval")
        return await _call(operation, args)

    return handler


def calendars_or_create(operation, args, username, password):
    from caldav import DAVClient
    from caldav.lib.error import ConsistencyError

    with DAVClient(
        url=calendar_events.ICLOUD_URL, username=username, password=password, timeout=12
    ) as client:
        calendars = client.principal().calendars()
        names = sorted(str(cal.name) for cal in calendars if cal.name)
        if operation == "list":
            return {"status": "ok", "calendars": names}
        target = args["calendar"].strip()
        matches = [
            cal
            for cal in calendars
            if str(cal.name or "").casefold() == target.casefold()
        ]
        if not target or len(matches) != 1:
            return {
                "status": "calendar_required",
                "ok": False,
                "calendars": names,
                "error": "Choose one unambiguous calendar by its exact name.",
            }
        title = args["title"].strip()
        if not title or len(title) > 300:
            raise ValueError("Provide an event title of 1 to 300 characters.")
        begins, finishes = event_bounds(args)
        calendar = matches[0]
        from . import calendar_changes

        if operation == "direct":
            if (
                not calendar_changes.selected(calendar)
                or args.get("scope") == "series"
                or args.get("frequency")
            ):
                return {"ok": False, "status": "approval_needed"}
            operation = args["operation"]
            if (
                operation not in ("create", "edit")
                or operation == "edit"
                and not args.get("uid")
            ):
                return {"ok": False, "status": "invalid_request"}
            if not calendar_changes.free_for_request(
                calendars, calendar, args, event_bounds
            ):
                return {
                    "ok": False,
                    "status": "conflict",
                    "error": "Requested time overlaps an existing commitment.",
                }
        if operation in {"edit", "cancel"} and args.get("uid"):
            result = calendar_changes.change(
                client, calendar, args, operation, event_bounds
            )
            if result.get("status") == "cancelled":
                from . import availability, migrations

                if migrations.active():
                    availability.confirmed_cancel(
                        calendar_changes.calendar_key(calendar),
                        args["uid"],
                        args.get("instance", ""),
                        args.get("scope") == "series",
                    )
            return result
        if operation in {"edit", "cancel"}:
            return revise_event(client, calendar, args, operation)
        identity = json.dumps(
            [str(calendar.url), title, begins.isoformat(), finishes.isoformat()]
        )
        uid = str(uuid5(NAMESPACE_URL, identity))
        try:
            extra = {}
            if args.get("location"):
                extra["location"] = args["location"]
            if args.get("frequency"):
                extra["rrule"] = {
                    "freq": args["frequency"].upper(),
                    "interval": args.get("interval", 1),
                }
                if isinstance(begins, datetime):
                    begins, finishes = (
                        begins.astimezone(nova_config.zone()),
                        finishes.astimezone(nova_config.zone()),
                    )
            created = calendar_changes.submit(
                calendar,
                uid,
                "CREATE",
                None,
                lambda: calendar.add_event(
                    uid=uid,
                    summary=title,
                    dtstart=begins,
                    dtend=finishes,
                    no_overwrite=True,
                    **extra,
                ),
            )
            if getattr(created, "status", None) == 409:
                return {
                    "ok": False,
                    "status": "conflict",
                    "error": "Search before retrying this creation.",
                }
        except ConsistencyError:
            return {
                "status": "conflict",
                "ok": False,
                "error": "An event with this identity already exists or iCloud rejected the create. Search before retrying.",
            }
        return {
            "status": "created",
            "calendar": str(calendar.name),
            "title": title,
            "start": begins.isoformat(),
            "end": finishes.isoformat(),
        }


@asynccontextmanager
async def serve():
    username = os.getenv("ICLOUD_CALDAV_USERNAME")
    password = os.getenv("ICLOUD_CALDAV_APP_PASSWORD")
    if not username or not password:
        yield
        return
    logging.getLogger("caldav").setLevel(logging.CRITICAL + 1)
    lock = asyncio.Lock()

    async def handle(reader, writer):
        operation = None
        try:
            request = json.loads(await asyncio.wait_for(reader.readline(), 5))
            operation, args = request["operation"], request["args"]
            if operation not in {
                "search",
                "list",
                "create",
                "edit",
                "cancel",
                "direct",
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
                        if result.get("status") in ("created", "edited", "cancelled"):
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
                if operation in {"create", "edit", "cancel", "direct"}
                else "unavailable",
                "ok": False,
            }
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
            if operation in {"create", "edit", "cancel", "direct"} and writer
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


async def create_event(args, ctx):
    if not ctx.approval_id:
        raise RuntimeError("Calendar creation requires the user’s approval.")
    return await _call("create", args)


async def direct(args, ctx):
    from . import calendar_categories as categories
    from .calendar_changes import direct_request

    if args["operation"] == "create":
        draft = categories.consume(ctx)
        calendar, chosen = categories.choose(args, ctx)
        if direct_request(args, ctx):
            if not calendar:
                return categories.clarify(args, ctx)
        elif draft and chosen and (ctx.user_text or "").strip(" .!?").casefold() in {
            calendar.casefold(), "use " + calendar.casefold(), calendar.casefold() + " please",
            "my " + calendar.casefold() + " calendar", calendar.casefold() + " calendar",
        }:
            args = draft
        else:
            return {"ok": False, "status": "approval_needed",
                    "error": "Use the approval-based calendar tool."}
        args = dict(args, calendar=calendar)
        result = await _call("direct", args)
        if chosen and result.get("status") == "created":
            categories.remember(args, ctx)
        return result
    if not args.get("calendar") or not direct_request(args, ctx):
        return {
            "ok": False,
            "status": "approval_needed",
            "error": "Use the approval-based calendar tool.",
        }
    return await _call("direct", args)


async def series_change(args, ctx):
    if not ctx.approval_id:
        raise RuntimeError("Series changes require approval")
    return await _call(args["operation"], dict(args, scope="series"))
