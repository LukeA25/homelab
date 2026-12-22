"""Authenticated planning operations shared by Home and conversation tools."""

import hashlib
import json
import sqlite3
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException

from . import automations, dispatch, goals, gym, homework, schedule, tasks, v2
from .tools import CallContext

router = APIRouter(prefix="/api/v2")


async def inspect(args, ctx):
    attendance = await gym.progress() if ctx.device.allows("gym.read") else None
    with automations.connection() as db:
        zone = schedule.zone_for(db)
        now = time.time()
        today = datetime.fromtimestamp(now, zone).date()
        selected = date.fromisoformat(args["day"]) if args.get("day") else today
        result = {
            "gym": attendance,
            "today": str(today),
            "day": str(selected),
            "zone": str(zone),
            "goals": [],
        }
        for goal in db.execute(
            "SELECT * FROM goals WHERE archived=0 ORDER BY title LIMIT 200"
        ):
            if goal["source"] == "gym" and not ctx.device.allows("gym.read"):
                continue
            on = (
                selected
                if args.get("day")
                else datetime.fromtimestamp(now, ZoneInfo(goal["zone"])).date()
            )
            summary = goals.progress(db, goal, on)
            if goal["cadence"] in ("day", "week"):
                step = timedelta(days=1 if goal["cadence"] == "day" else 7)
                summary["history"] = []
                for n in reversed(range(1, 8)):
                    past = goals.progress(db, goal, on - step * n)
                    if past["target"] is not None:
                        summary["history"].append(
                            {
                                k: past[k]
                                for k in ("first", "confirmed", "target", "state")
                            }
                        )
            result["goals"].append(summary)
        if ctx.device.allows("calendar.read"):
            first = datetime.combine(selected, datetime.min.time(), zone)
            result["commitments"] = [
                dict(r)
                for r in db.execute(
                    """SELECT id,title,starts,ends,revision
                FROM commitments WHERE status='planned' AND ends>? AND starts<? ORDER BY starts LIMIT 100""",
                    (first.timestamp(), (first + timedelta(days=1)).timestamp()),
                )
            ]
        result["tasks"] = [
            dict(r)
            for r in db.execute("""SELECT * FROM tasks ORDER BY
            status='done',day IS NULL,day,deadline,title LIMIT 250""")
        ]
        result["activities"] = [
            dict(r)
            for r in db.execute(
                """SELECT * FROM activities WHERE
            day BETWEEN ? AND ? AND withdrawn=0 AND (source IS NULL OR ?)
            ORDER BY day DESC, recorded DESC LIMIT 200""",
                (
                    str(selected - timedelta(days=30)),
                    str(selected),
                    ctx.device.allows("gym.read"),
                ),
            )
        ]
    if ctx.device.allows("homework.read"):
        try:
            result["homework"] = await homework.list_assignments(limit=500)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            result["homework"] = {"unavailable": True}
    return result


async def change(args, ctx):
    token = ctx.action_id or ctx.request_id
    if not ctx.device.allows("planning.read") or not token:
        return {"ok": False, "error": "Planning access and request identity required"}
    digest = hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()
    try:
        with automations.connection(transaction=True) as db:
            previous = db.execute(
                "SELECT digest,result FROM planning_receipts WHERE device=? AND token=?",
                (ctx.device.id, token),
            ).fetchone()
            if previous:
                if digest != previous[0]:
                    raise ValueError("Request key already used")
                return json.loads(previous[1])
            action = args["action"]
            now = time.time()
            if action in ("task", "goal", "record") and "id" in args:
                raise ValueError("Omit ID for new entries")
            if action == "archive" and not ctx.approval_id:
                raise ValueError("Archiving requires approval")
            if not ctx.device.allows("gym.read"):
                linked = [args.get("id"), *args.get("goals", [])]
                if (
                    any(
                        db.execute(
                            "SELECT 1 FROM goals WHERE id=? AND source='gym'", (key,)
                        ).fetchone()
                        for key in linked
                    )
                    or db.execute(
                        "SELECT 1 FROM activities WHERE id=? AND source LIKE 'gym:%'",
                        (args.get("id"),),
                    ).fetchone()
                ):
                    raise ValueError("Gym access required")
            if action in ("record", "correct"):
                result = goals.record(db, args, now)
            elif action in ("goal", "target", "pause", "resume", "rename", "archive"):
                result = goals.change(db, args, ctx.device, now)
            else:
                result = tasks.change(db, args, ctx.device, now)
            db.execute(
                "INSERT INTO planning_receipts VALUES(?,?,?,?)",
                (ctx.device.id, token, digest, json.dumps(result)),
            )
            return result
    except KeyError as exc:
        return {"ok": False, "error": f"Missing {exc.args[0]}"}
    except (ValueError, sqlite3.IntegrityError) as exc:
        return {
            "ok": False,
            "error": str(exc)
            if isinstance(exc, ValueError)
            else "Planning record conflicts with existing data",
        }


principal = Depends(v2.principal)


async def home(device=principal):
    if not device.allows("app.home") or not device.allows("planning.read"):
        raise HTTPException(403, "Planning access required")
    return device


planning_access = Depends(home)


@router.get("/plan")
async def view(day: str | None = None, device=planning_access):
    try:
        return await inspect({"day": day}, CallContext(device, None, None))
    except ValueError:
        raise HTTPException(422, "Use an ISO date")


@router.post("/plan/{name}")
async def mutate(
    name: str,
    args: dict,
    device=planning_access,
    idempotency_key: str = Header(min_length=12, max_length=100),
):
    if name not in ("change_plan", "change_schedule", "archive_goal"):
        raise HTTPException(404)
    ctx = CallContext(
        device, None, idempotency_key, action_id="home-plan:" + idempotency_key
    )
    result = await dispatch.call(name, args, ctx)
    if not result["ok"] and result.get("status") != "approval_required":
        error = (
            result.get("error")
            or result.get("result", {}).get("error")
            or "Check the latest state before retrying"
        )
        status = (
            403
            if "permitted" in error
            else 409
            if result.get("status") in ("conflict", "outcome_unknown")
            or "changed" in error
            else 422
        )
        raise HTTPException(status, error)
    return result


@router.get("/gym-progress")
async def gym_view(device=principal):
    if not device.allows("app.gym") or not device.allows("gym.read"):
        raise HTTPException(403, "Gym access required")
    return {"goal": await gym.progress()}
