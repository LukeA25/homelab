"""Authorized tool dispatch: scope check, policy, approvals and audit for every call."""

from __future__ import annotations

import time
from typing import Any

from . import approvals, audit, devices, jobs, migrations, references, registry
from .config import settings
from .tools import DESCRIBE, HANDLERS, UNSTORED, CallContext


async def call(name: str, args: dict[str, Any], ctx: CallContext) -> dict[str, Any]:
    """Run a capability requested by the model on behalf of ctx.device."""
    cap = registry.get(name)
    if cap is None or name not in HANDLERS:
        audit.operation("tool_denied", decision="unknown_tool")
        return {"ok": False, "error": f"Unknown tool: {name}"}
    if cap.policy == "forbidden":
        audit.operation("tool_denied", tool=name, args=args, decision="forbidden")
        return {"ok": False, "error": "That action is not available."}
    if ctx.device.legacy and migrations.active() and (cap.policy == "approval" or name == "ask_worker"):
        return {"ok": False, "status": "denied", "error": "An enrolled device is required"}
    active = devices.get_active(ctx.device.id, allow_legacy=ctx.device.legacy)
    if not active or not active.allows(cap.scope) or not ctx.device.allows(cap.scope):
        audit.operation("tool_denied", tool=name, args=args, decision="out_of_scope", scope=cap.scope)
        return {"ok": False, "error": "That action is not permitted from this device."}
    try:
        registry.validate_args(cap, args)
    except registry.ArgumentError as exc:
        audit.operation("tool_denied", tool=name, args=args, decision="invalid_args", error=str(exc))
        return {"ok": False, "error": f"Invalid arguments: {exc}"}

    if migrations.active() and ctx.action_id and (cap.effect == "write" or name == "ask_worker"):
        cached = jobs.begin_request(ctx.device.id, ctx.action_id, approvals.digest(name, args, ctx.session_id))
        if cached is not None:
            return cached
        outcome = await _authorized(name, args, ctx, cap)
        jobs.finish_request(ctx.device.id, ctx.action_id, outcome)
        return outcome
    return await _authorized(name, args, ctx, cap)


async def _authorized(name, args, ctx, cap):
    if cap.policy == "approval":
        if ctx.approval_handled:
            return {"ok":False,"status":"already_handled","error":"Use the existing confirmation outcome."}
        text = spoken = registry.read_back(cap, args)
        clear = False
        if cap.ask == "unclear":
            # Name the item so the user and the consent check judge the same thing.
            try:
                label = await DESCRIBE[name](args)
            except Exception:
                label = None
            if label:
                spoken = f"Delete {label}?"
                if name not in UNSTORED:
                    text = spoken
                clear = await approvals.requested(ctx.user_text, spoken, ctx.device.id, ctx.session_id)
        approval = approvals.create(
            capability=name,
            args=args,
            read_back=text,
            device_id=ctx.device.id,
            session_id=ctx.session_id,
            request_id=ctx.request_id,
            ttl_seconds=settings()["approval_ttl_seconds"],
        )
        audit.operation(
            "approval_requested", tool=name, args=args, approval_id=approval["id"], read_back=text
        )
        if clear:
            out = await resolve_and_run(approval["id"], "yes", "request", ctx)
            if out.get("status") == "executed":
                return {"ok": True, "result": out["result"]}
            return out
        return {
            "ok": False,
            "status": "approval_required",
            "approval_id": approval["id"],
            "read_back": spoken,
            "instruction": (
                "Ask once whether to proceed with the exact change. "
                "Only the gateway can resolve this. Do not repeat the call."
            ),
        }

    return await _run(name, args, ctx)


async def _run(name: str, args: dict[str, Any], ctx: CallContext) -> dict[str, Any]:
    started = time.monotonic()
    try:
        from . import action_history
        tracked = name in action_history.TOOLS and args.get("action") not in {
            "travel", "complete_checkin", "discuss", "defer", "decline"
        }
        token = action_history.active.set((ctx,name,args,registry.get(name).scope) if tracked else None)
        try:
            result = await HANDLERS[name](args, ctx)
        finally:
            action_history.active.reset(token)
    except Exception as exc:
        audit.operation(
            "tool_call", tool=name, args=args, ok=False, error=str(exc),
            approval_id=ctx.approval_id, duration_ms=int((time.monotonic() - started) * 1000),
        )
        return {"ok": False, "error": "No confirmed result", "status": "outcome_unknown"}
    ok = not (isinstance(result, dict) and result.get("ok") is False)
    references.record(ctx, registry.get(name), args, result, ok)
    audit_result = result
    if name.startswith("calendar_") or name in {"undo_action", "inspect_plan", "change_plan", "archive_goal", "find_free_time"}:
        audit_result = {"status": result.get("status", "ok" if ok else "failed")}
    audit.operation(
        "tool_call", tool=name, args=args, ok=ok, result=audit_result,
        approval_id=ctx.approval_id, duration_ms=int((time.monotonic() - started) * 1000),
    )
    if name == "change_schedule" and not ok:
        return {"ok": False, "status": result["status"], "error": result["error"]}
    if name == "ask_worker":
        state = {"timeout": "pending", "queued": "pending", "running": "pending",
                 "error": "failed", "unknown": "outcome_unknown"}.get(result.get("status"))
        if state:
            return {"ok": False, "status": state, "job_id": result.get("id"), "result": result}
    return {"ok": ok, "result": result}


async def resolve_and_run(approval_id: str, decision: str, via: str, ctx: CallContext) -> dict[str, Any]:
    """Apply the user's decision to a pending approval; on yes, run exactly the approved call."""
    active = devices.get_active(ctx.device.id, allow_legacy=ctx.device.legacy)
    if not active or active.scopes != ctx.device.scopes:
        return {"ok": False, "status": "denied", "error": "Device authorization changed"}
    row = approvals.resolve(approval_id, decision, via, active, ctx.session_id)
    if row is None:
        audit.operation("approval_resolve_failed", approval_id=approval_id, decision=decision, via=via)
        return {"ok": False, "status": "not_pending", "error": "That request is no longer pending."}
    audit.operation(
        f"approval_{row['status']}", approval_id=approval_id, tool=row["capability"], via=via,
        evidence=ctx.user_text,
    )
    if row["status"] != "approved":
        return {"ok": False, "status": row["status"], "read_back": row["read_back"]}

    cap = registry.get(row["capability"])
    if cap is None or cap.policy != "approval" or not ctx.device.allows(cap.scope):
        approvals.record_result(approval_id, False, {"error": "not permitted"})
        audit.operation("tool_denied", tool=row["capability"], decision="out_of_scope_at_approval")
        return {"ok": False, "status": "denied", "error": "That action is not permitted from this device."}

    run_ctx = CallContext(
        device=ctx.device, session_id=row["session_id"], request_id=ctx.request_id,
        user_text=ctx.user_text, approval_id=approval_id,
    )
    outcome = await _run(row["capability"], row["args"], run_ctx)
    state = None
    result = outcome.get("result") or {}
    if outcome.get("status") == "outcome_unknown" or result.get("status") == "unknown":
        state = "outcome_unknown"
    elif result.get("status") in ("started", "queued", "running", "timeout"):
        state = "running"
    elif result.get("status") in ("failed", "error"):
        outcome["ok"] = False
    approvals.record_result(approval_id, outcome["ok"], result or outcome.get("error"), state)
    if state:
        outcome.update(status="pending" if state == "running" else state, job_id=approval_id)
    return {"status": "executed" if outcome["ok"] else "failed", "read_back": row["read_back"], **outcome}
