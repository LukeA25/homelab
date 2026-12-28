"""Capability handlers. Schemas, scopes and policies live in capabilities.yaml."""

from __future__ import annotations

import json
from dataclasses import dataclass
import re
from typing import Any, Awaitable, Callable

from . import schedule, jobs, migrations, approvals, automations, calendar_events, calendar_service, context_files, finance, gym, guitar, ha, homework, monitoring, planning, nova_config, observations, ops_client, sessions, worker_client
from .devices import Device
from . import artifacts, availability, evidence, passes, wake


@dataclass
class CallContext:
    device: Device
    session_id: str | None
    request_id: str | None
    user_text: str | None = None
    approval_id: str | None = None
    action_id: str | None = None
    approval_handled: bool = False


Handler = Callable[[dict[str, Any], CallContext], Awaitable[Any]]


async def _set_room_lights(args: dict[str, Any], ctx: CallContext) -> Any:
    payload: dict[str, Any] = {"on": bool(args["on"])}
    for key in ("brightness_pct", "color_temp_kelvin"):
        if args.get(key) is not None:
            payload[key] = args[key]
    return await ha.set_room(args["room_id"], payload)


async def _add_homework(args: dict[str, Any], ctx: CallContext) -> Any:
    return await homework.create_assignment(
        title=args["title"], course_code=args["course_code"], due=args["due"], notes=args.get("notes")
    )


def _rewrite(kind: str) -> Handler:
    async def handler(args: dict[str, Any], ctx: CallContext) -> Any:
        return context_files.rewrite(kind, args["content"], reason=args["reason"], evidence=ctx.user_text)

    return handler


async def _cursor_status(args: dict[str, Any], ctx: CallContext) -> Any:
    pending = [
        {"id": a["id"], "prompt": a["args"].get("prompt")}
        for a in approvals.recent("propose_cursor_edit", limit=10)
        if ctx.device.allows("worker.change") and a["device_id"] == ctx.device.id and a["status"] == "pending"
    ]
    try:
        health = await worker_client.health()
        recent = await worker_client.list_jobs(limit=5)
    except Exception as exc:
        return {"worker_reachable": False, "error": str(exc), "pending_approvals": pending}
    return {
        "worker_reachable": True,
        "cursor_configured": health.get("cursor_configured"),
        "recent_jobs": [
            {"id": j["id"], "kind": j["kind"], "status": j["status"], "prompt": (j.get("prompt") or "")[:160]}
            for j in recent if _owns_worker_job(ctx.device, j["id"])
        ],
        "pending_approvals": pending,
        "note": "Change requests run only after the user says yes or taps Confirm.",
    }


async def _ask_worker(args: dict[str, Any], ctx: CallContext) -> Any:
    if not migrations.active():
        return await worker_client.ask(args["question"])
    with jobs.transaction() as db:
        job = jobs.create(db, ctx.device.id, "worker.query", "ask_worker", "Worker question",
                          session=ctx.session_id, correlation=ctx.request_id, status="running")
        db.execute("UPDATE jobs SET source=id,lease=? WHERE id=?", (jobs.time.time()+120, job["id"]))
    try:
        result = await worker_client.ask_tracked(job["id"], args["question"])
        state = {"done": "succeeded", "error": "failed", "timeout": "running"}.get(result.get("status"), "outcome_unknown")
    except Exception:
        result = {"id": job["id"], "status": "unknown", "ok": False}
        state = "outcome_unknown"
    with jobs.transaction() as db:
        jobs.change(db, job["id"], state)
        db.execute("UPDATE jobs SET lease=NULL WHERE id=?", (job["id"],))
    return result


async def _propose_cursor_edit(args: dict[str, Any], ctx: CallContext) -> Any:
    # Reached only after approval; the approval id doubles as the job id.
    if not ctx.approval_id:
        raise RuntimeError("change requests require an approval")
    return await worker_client.submit_change(ctx.approval_id, args["prompt"])


async def _monitor_status(args, ctx):
    return monitoring.diagnostics()


async def _ops_status(args, ctx):
    request_id = args["request_id"]
    if not re.fullmatch(r"[0-9a-f]{12}", request_id):
        raise ValueError("Invalid operations request ID")
    req = await ops_client.get_request(request_id)
    return {key: req.get(key) for key in ("id", "stack", "operation", "status", "expires_at")}


def _owns_worker_job(device, key):
    if jobs.owns(device, key):
        return True
    owner = approvals.get(key)
    return bool(owner and owner["capability"] == "propose_cursor_edit"
                and owner["device_id"] == device.id and device.allows("worker.change"))


async def _worker_job(args, ctx):
    job_id = args["job_id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", job_id):
        raise ValueError("Invalid worker job ID")
    if not _owns_worker_job(ctx.device, job_id):
        return {"status": "unknown"}
    job = await worker_client.get_job(job_id)
    if job is None:
        return {"status": "unknown"}
    return {key: job.get(key) for key in ("id", "status", "result", "error", "request_id")}


async def _list_ops_requests(args: dict[str, Any], ctx: CallContext) -> Any:
    return {"requests": await ops_client.pending_requests()}


async def _approve_ops_request(args: dict[str, Any], ctx: CallContext) -> Any:
    if not ctx.approval_id:
        raise RuntimeError("protected operations require an approval")
    req = await ops_client.get_request(args["request_id"])
    # The read-back used the model's stack/operation; refuse if they don't match the real request.
    if req.get("stack") != args["stack"] or req.get("operation") != args["operation"]:
        raise RuntimeError(
            f"request {args['request_id']} is {req.get('operation')} on {req.get('stack')}, not what was read back"
        )
    return await ops_client.execute(args["request_id"], ctx.approval_id)


async def _search_memory(args: dict[str, Any], ctx: CallContext) -> Any:
    from . import facts, migrations
    if migrations.active():
        return {"results": sessions.search(args["query"], limit=8, device_id=ctx.device.id),
                "memories": facts.search(ctx.device, args["query"], limit=4)}
    hits = sessions.search(args["query"], limit=8, device_id=ctx.device.id)
    return {"results": hits, "note": "Snippets mark matches with [brackets]."} if hits else {"results": [], "note": "Nothing found."}


async def _read_user_model(args: dict[str, Any], ctx: CallContext) -> Any:
    return {
        "user_model": context_files.read("user_model"),
        "recent_observations": [
            {"ts": o["ts"], "kind": o["kind"], "text": o["text"]} for o in observations.recent(20)
        ],
    }


async def _recent_conversations(args: dict[str, Any], ctx: CallContext) -> Any:
    return {"conversations": [
        {"id": s["id"], "mode": s["mode"], "started_at": s["started_at"], "summary": s["summary"] or "(not summarized yet)"}
        for s in sessions.recent(limit=args.get("limit", 5), device_id=ctx.device.id)
    ]}


async def _forget_memory(args, ctx):
    from . import facts, knowledge
    if not ctx.approval_id:
        return {"ok": False, "error": "Confirmation required"}
    with knowledge.connection() as db:
        try:
            if facts.lookup(db, args["id"])["revision"] == args["revision"]:
                return {"status":"queued", "notice":"Close active conversations to finish deletion."}
        except LookupError:
            pass
    return {"ok":False,"error":"Reload this memory before deleting"}


async def _correct_memory(args, ctx):
    from . import facts
    try:
        facts.correct(args["id"], args["revision"], args["text"], ctx.device)
        return {"ok": True}
    except (LookupError, ValueError):
        return {"ok": False, "error": "Reload this memory before editing"}


async def _note_observation(args: dict[str, Any], ctx: CallContext) -> Any:
    record = observations.add(
        args["text"], kind=args["kind"], topics=args.get("topics"),
        source={"type": "conversation", "session": ctx.session_id, "device": ctx.device.id, "evidence": ctx.user_text},
    )
    return {"ok": True, "id": record["id"]} if record else {"ok": False, "error": "Suppressed memory"}


async def _get_settings(args: dict[str, Any], ctx: CallContext) -> Any:
    return {"settings": nova_config.describe()}


async def _update_setting(args: dict[str, Any], ctx: CallContext) -> Any:
    return nova_config.update(args["key"], args["value"], reason=args["reason"], evidence=ctx.user_text)


async def _list_reminders(args, ctx):
    return automations.listing()


async def _change_automation(args, ctx):
    return automations.change_rule(args, ctx)


async def _change_reminder(args, ctx):
    return automations.change_reminder(args, ctx)


async def _record_reminder_plan(args, ctx):
    return automations.record_plan(args, ctx)


def _noargs(fn: Callable[[], Awaitable[Any]]) -> Handler:
    async def handler(args: dict[str, Any], ctx: CallContext) -> Any:
        return await fn()

    return handler


async def _control_voice_work(args,ctx):
    from . import voice_work
    return await voice_work.control(args,ctx)


async def _close_session(args, ctx):
    from . import ending
    intent = ending.intent(ctx.user_text)
    if not intent and ending.safe_model_wrap_up(ctx.user_text):
        intent = "wrap_up"
    if not ctx.session_id or not intent or (
        intent == "wrap_up" and approvals.pending_for(ctx.device.id, ctx.session_id)
    ):
        return {"ok": False, "error": "Leave the conversation open."}
    return {"status": "close_after_reply", "instruction": "Say a brief goodbye once and stop."}


async def _inspect_plan(args, ctx):
    from . import agenda
    return await agenda.inspect(args,ctx)


async def _change_plan(args,ctx):
    from . import agenda
    return await agenda.change(args,ctx)


async def _undo_action(args,ctx):
    from . import action_history
    return await action_history.undo(args,ctx)


HANDLERS: dict[str, Handler] = {
    "inspect_wake": wake.read,
    "change_wake": wake.change,
    "link_wake": wake.link,
    "find_free_time": availability.find,
    "create_visual": artifacts.create_tool,
    "revise_visual": artifacts.revise_tool,
    "list_visuals": artifacts.list_tool,
    "show_visual": artifacts.show_tool,
    "cancel_visual": artifacts.cancel_tool,
    "review_day": evidence.review,
    "inspect_checkins": passes.inspect,
    "practice_checkin": passes.practice,
    "inspect_plan": _inspect_plan,
    "change_plan": _change_plan,
    "undo_action": _undo_action,
    "archive_goal": lambda args,ctx: _change_plan(dict(args,action="archive"),ctx),
    "control_voice_work": _control_voice_work,
    "close_session": _close_session,
    "finance_budget": finance.ledger("budget"),
    "finance_categories": finance.ledger("categories"),
    "finance_investments": finance.ledger("investments"),
    "finance_transactions": finance.ledger("transactions"),
    "finance_add": finance.ledger("add"),
    "finance_edit": finance.ledger("edit"),
    "finance_assign": finance.ledger("assign"),
    "finance_projection": finance.ledger("projection"),
    "finance_rule": finance.ledger("rule"),
    "finance_delete": finance.ledger("delete"),
    "gym_activity": gym.journal,
    "gym_log_weight": gym.journal,
    "gym_log_set": gym.journal,
    "guitar_list_songs": guitar.library("songs", "GET"),
    "guitar_add_song": guitar.library("songs", "POST"),
    "guitar_edit_song": guitar.library("songs", "PATCH"),
    "guitar_delete_song": guitar.library("songs", "DELETE"),
    "guitar_list_playlists": guitar.library("playlists", "GET"),
    "guitar_add_playlist": guitar.library("playlists", "POST"),
    "guitar_edit_playlist": guitar.library("playlists", "PATCH"),
    "guitar_delete_playlist": guitar.library("playlists", "DELETE"),
    "get_system_health": monitoring.system_health,
    "get_homework": homework.get_assignment,
    "edit_homework": homework.edit_assignment,
    "delete_homework": homework.delete_assignment,
    "get_rooms": _noargs(ha.get_rooms),
    "set_room_lights": _set_room_lights,
    "apply_scene": lambda args, ctx: ha.apply_scene(args["scene"]),
    "set_tv_app": lambda args, ctx: ha.set_tv_app(args["app"]),
    "get_weather": _noargs(ha.get_weather),
    "list_homework": lambda args, ctx: homework.list_assignments(**args),
    "add_homework": _add_homework,
    "get_gym_goals": _noargs(gym.goals),
    "get_gym_weekly_review": _noargs(gym.weekly_review),
    "get_finance_summary": _noargs(finance.get_summary),
    "update_persona": _rewrite("persona"),
    "update_profile": _rewrite("profile"),
    "cursor_status": _cursor_status,
    "ask_worker": _ask_worker,
    "propose_cursor_edit": _propose_cursor_edit,
    "monitor_status": _monitor_status,
    "calendar_day": calendar_events.read_day,
    "calendar_search": calendar_service.search_events,
    "calendar_list": calendar_service.list_calendars,
    "calendar_direct": calendar_service.direct,
    "learning_goals": planning.learning_goals,
    "recent_place_events": planning.recent_places,
    "worker_job": _worker_job,
    "ops_request_status": _ops_status,
    "list_ops_requests": _list_ops_requests,
    "approve_ops_request": _approve_ops_request,
    "search_memory": _search_memory,
    "read_user_model": _read_user_model,
    "recent_conversations": _recent_conversations,
    "forget_memory": _forget_memory,
    "correct_memory": _correct_memory,
    "note_observation": _note_observation,
    "list_reminders": _list_reminders,
    "inspect_schedule": schedule.listing,
    "change_schedule": schedule.change,
    "change_automation": _change_automation,
    "change_reminder": _change_reminder,
    "record_reminder_plan": _record_reminder_plan,
    "get_settings": _get_settings,
    "update_setting": _update_setting,
}

# Names the exact item for capabilities that ask only when a request is unclear.
# A forgotten fact must not survive in the approval record, so its label is never stored.
UNSTORED = {"forget_memory"}


async def _describe_memory(args):
    from . import facts, knowledge
    with knowledge.connection() as db:
        item = facts.lookup(db, args["id"])
    if item["revision"] != args["revision"]:
        raise ValueError("Reload this memory")
    return f'the saved memory "{item["text"][:300]}"'


DESCRIBE = {
    "forget_memory": _describe_memory,
    "delete_homework": homework.describe,
    "guitar_delete_song": guitar.describe("songs"),
    "guitar_delete_playlist": guitar.describe("playlists"),
}


def parse_tool_args(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}
