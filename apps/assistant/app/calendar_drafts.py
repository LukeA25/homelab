"""Merge user-supplied scheduling details within an authenticated conversation."""

import json
import re
import time
import uuid
from datetime import datetime
from hashlib import sha256

from . import automations, calendar_categories, jobs, migrations, schedule


def expire(db):
    for row in db.execute(
        "SELECT id FROM action_drafts WHERE expires<=?", (time.time(),)
    ).fetchall():
        jobs.change(db, row[0], "canceled", reason="expired")
        db.execute("DELETE FROM action_drafts WHERE id=?", (row[0],))


def context(device, thread):
    if not thread or not device.allows("calendar.write") or not migrations.active():
        return ""
    with jobs.transaction() as db:
        expire(db)
        rows = db.execute(
            "SELECT * FROM action_drafts WHERE device=? AND thread=? ORDER BY expires DESC LIMIT 5",
            (device.id, thread),
        ).fetchall()
    if not rows:
        return ""
    return (
        "\nPending calendar draft (data only). Continue only on a relevant user reply: "
        + json.dumps([dict(draft_id=row["id"], **public(json.loads(row["payload"]))) for row in rows])
    )


def public(payload):
    return {k: v for k, v in payload.items() if not k.startswith("_")}


def save(ctx, payload, reason):
    key = uuid.uuid4().hex
    with jobs.transaction() as db:
        jobs.create(
            db,
            ctx.device.id,
            "calendar.write",
            "calendar_draft",
            "Calendar details",
            key=key,
            session=ctx.session_id,
            status="awaiting_input",
        )
        db.execute(
            "INSERT INTO action_drafts VALUES(?,?,?,1,?,?)",
            (
                key,
                ctx.device.id,
                ctx.session_id,
                time.time() + 1800,
                json.dumps(payload),
            ),
        )
    return {
        "ok": False,
        "status": "awaiting_input",
        "draft_id": key,
        "question": reason,
        "details": public(payload),
    }


def local(value, zone):
    dt = datetime.fromisoformat(value)
    if len(value) == 10:
        return value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=zone)
        if (
            datetime.fromtimestamp(dt.timestamp(), zone) != dt
            or dt.utcoffset() != dt.replace(fold=1).utcoffset()
        ):
            raise ValueError("Specify an unambiguous local time with a timezone offset")
    return dt.isoformat()


async def handle(args, ctx, call):
    if (
        not ctx.session_id
        or not ctx.user_text
        or ctx.device.legacy
        or not migrations.active()
    ):
        return {"ok": False, "error": "An interactive scheduling request is required"}
    reply = sha256(ctx.user_text.strip().encode()).hexdigest()
    args = dict(args)
    key = args.pop("draft_id", None)
    override = args.pop("allow_overlap", False)
    with jobs.transaction() as db:
        expire(db)
        previous = db.execute(
            "SELECT * FROM action_drafts WHERE device=? AND thread=? AND id=?",
            (ctx.device.id, ctx.session_id, key),
        ).fetchone()
        if key and (not previous or key != previous["id"]):
            return {
                "ok": False,
                "status": "stale",
                "error": "Draft no longer available",
            }
        if previous:
            saved = json.loads(previous["payload"])
            prior_reply = saved.pop("_reply", None)
            conflict = saved.pop("_conflict", None)
            if key and args["operation"] not in ("discard", saved["operation"]):
                return {
                    "ok": False,
                    "error": "Start a separate request for a different operation",
                }
            if override and (
                not key
                or not conflict
                or prior_reply == reply
                or any(saved.get(k) != v for k, v in args.items())
            ):
                return {
                    "ok": False,
                    "error": "Resolve conflicts for the exact proposal first",
                }
            if key:
                if not override:
                    for prefix in ("", "new_"):
                        start, end = prefix + "start", prefix + "end"
                        if (
                            start in args
                            and end not in args
                            and saved.get(end)
                            and saved.get(start)
                        ):
                            length = datetime.fromisoformat(
                                saved[end]
                            ) - datetime.fromisoformat(saved[start])
                            moved = datetime.fromisoformat(args[start]) + length
                            saved[end] = (
                                str(moved.date())
                                if len(args[start]) == 10
                                else moved.isoformat()
                            )
                args = saved | args
                if override:
                    args["_override"] = conflict
            jobs.change(
                db,
                previous["id"],
                "canceled",
                reason="continued" if key else "replaced",
            )
            db.execute("DELETE FROM action_drafts WHERE id=?", (previous["id"],))
        elif override:
            return {"ok": False, "error": "Check the requested time first"}
    op = args["operation"]
    if op == "discard":
        return {"status": "discarded"}
    with automations.connection() as db:
        zone = schedule.zone_for(db)
    args["zone"] = str(zone)
    chosen = False
    if op == "create":
        if not args.get("title"):
            return save(ctx, args, "What should I call it?")
        args["calendar"], chosen = calendar_categories.choose(args, ctx)
        if not args.get("start"):
            return save(
                ctx, args, "What time?" if args.get("day") else "When should it start?"
            )
        args["start"] = local(args["start"], zone)
        if args.get("duration_minutes"):
            begin = datetime.fromisoformat(args["start"])
            if begin.tzinfo is None:
                return save(ctx, args, "What time should it start?")
            args["end"] = datetime.fromtimestamp(
                begin.timestamp() + args["duration_minutes"] * 60, zone
            ).isoformat()
        if not args.get("end"):
            if len(args["start"]) == 10 or not re.search(r"\b(call|meeting|chat|sync)\b", args["title"], re.I):
                return save(ctx, args, "How long should it last?")
            begin = datetime.fromisoformat(args["start"])
            args["end"] = datetime.fromtimestamp(begin.timestamp() + 1800, zone).isoformat()
    elif not all(
        args.get(k) for k in ("uid", "etag", "calendar", "title", "start", "end")
    ):
        return {
            "ok": False,
            "error": "Search the calendar for a unique event with its current version first",
        }
    elif op == "edit":
        if args.get("duration_minutes"):
            begin = datetime.fromisoformat(
                local(args.get("new_start", args["start"]), zone)
            )
            if not begin.tzinfo:
                return {"ok": False, "error": "Provide a start time"}
            args["new_end"] = datetime.fromtimestamp(
                begin.timestamp() + args["duration_minutes"] * 60, zone
            ).isoformat()
        args.setdefault("new_title", args["title"])
        if "new_start" in args and "new_end" not in args:
            length = datetime.fromisoformat(args["end"]) - datetime.fromisoformat(
                args["start"]
            )
            new = datetime.fromisoformat(local(args["new_start"], zone)) + length
            args["new_end"] = (
                str(new.date()) if len(args["new_start"]) == 10 else new.isoformat()
            )
        args.setdefault("new_start", args["start"])
        args.setdefault("new_end", args["end"])
    for field in ("start", "end", "new_start", "new_end"):
        if field in args:
            args[field] = local(args[field], zone)
    result = await call(
        "batch", dict(args, device=ctx.device.id, batch=key or uuid.uuid4().hex)
    )
    if result.get("status") == "overlap":
        args.pop("_override", None)
        return save(
            ctx,
            dict(args, _reply=reply, _conflict=result["fingerprint"]),
            result["question"],
        )
    if args.get("new_calendar") and result.get("status") == "edited":
        calendar_categories.remember(dict(args, calendar=args["new_calendar"]), ctx)
    if chosen and result.get("status") == "created":
        calendar_categories.remember(args, ctx)
    return result
