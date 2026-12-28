from __future__ import annotations

import base64
import json
import logging
import re
import time
import uuid
from typing import Any

from . import providers, approvals, bootstrap, dispatch, memory, openai_client, registry, sessions
from .devices import Device
from .tools import CallContext, parse_tool_args

log = logging.getLogger("nova")


_LIGHT_TOOLS = {"set_room_lights", "apply_scene"}
_LIGHT_INTENT = re.compile(
    r"\b(lights?|lamps?|dim(?:mer)?|brighten|brightness)\b|"
    r"\b(bedroom|living\s*room)\b.{0,40}\b(on|off)\b|"
    r"\b(on|off)\b.{0,40}\b(bedroom|living\s*room)\b|"
    r"\b(sleep|study)\s*(mode|scene)?\b|"
    r"\b(wake\s*(up|scene|mode)?|good\s*morning)\b",
    re.I,
)
_CLAIMS_DONE = re.compile(r"\b(done|okay|ok|yep|turned|switched|set|dimmed|brightened)\b", re.I)
_LIGHT_NUDGE = (
    "You confirmed without calling a tool. Call set_room_lights or apply_scene now "
    "to actually change the lights. Do not reply until the tool has run."
)
_CURSOR_TOOLS = {"propose_cursor_edit"}
_CURSOR_INTENT = re.compile(
    r"\bsend (that|this|it|a message) to (cursor|the agent)\b|"
    r"\b(edit|change|update|fix).{0,40}\b(code|repo|homelab)\b",
    re.I,
)
_CURSOR_NUDGE = (
    "You answered without calling propose_cursor_edit. Call it now with the user's request. "
    "Do not reply until it has run."
)


async def settle_pending_approval(text: str, device: Device, session_id: str | None, request_id: str, *, before_resolution=None, pending=None, resolution=None) -> str | None:
    """Resolve only a clear decision on the bound proposal."""
    pending = pending or approvals.pending_for(device.id, session_id)
    if not pending:
        return None
    if pending.get("ambiguous"):
        return "The proposal is still pending. Multiple decisions are open. Use the matching Home card for a decision."
    choice = await approvals.interpret(text, pending)
    if choice == "unavailable":
        return "Confirmation could not be interpreted. Nothing ran. Offer the Home approval card."
    if choice in ("clarify", "unrelated"):
        return ("The proposal is still pending. Answer the user without repeating the tool. "
                "A new decision is required. Proposal data: " + pending["read_back"])
    decision = {"approve": "yes", "decline": "no", "modify": "other"}[choice]
    ctx = CallContext(device=device, session_id=session_id, request_id=request_id, user_text=text)
    if before_resolution:
        before_resolution()
    outcome = await dispatch.resolve_and_run(pending["id"], decision, "voice", ctx)
    if resolution is not None:
        resolution.update(decision=decision, ok=outcome.get("ok"), status=outcome.get("status"))
    what = pending["read_back"]
    if decision == "yes":
        detail = json.dumps(outcome.get("result") if outcome.get("ok") else outcome.get("error"), default=str)[:1500]
        state = "It ran successfully." if outcome.get("ok") else "It was approved but failed."
        if outcome.get("status") in ("pending", "outcome_unknown", "not_pending", "denied"):
            state = "Execution is not confirmed. Status: " + outcome["status"]
        return f"The user approved: {what}\n{state} Result: {detail}\nTell the user the outcome."
    if decision == "no":
        return f"The user declined: {what}\nIt was not run. Acknowledge briefly."
    return (f"The original proposal was withdrawn: {what}\n"
            "Use the user's changes to propose a replacement. Ask again before executing.")


def _proposal_from(name: str, args: dict[str, Any], out: dict[str, Any]) -> dict[str, Any] | None:
    if name == "propose_cursor_edit" and out.get("status") == "approval_required":
        return {"id": out["approval_id"], "prompt": args.get("prompt"), "status": "pending"}
    return None


async def _tool_loop(
    user_text: str,
    *,
    device: Device,
    session_id: str | None,
    request_id: str,
    history: list[dict[str, Any]] | None = None,
    on_status: Any = None,
    context="", stream_to=None, strong=False,
) -> tuple[str, list[dict[str, Any]], dict[str, Any] | None]:
    async def status(phase: str, **extra: Any) -> None:
        if on_status:
            await on_status({"type": "status", "phase": phase, **extra})

    approval_note = await settle_pending_approval(user_text, device, session_id, request_id)
    from . import calendar_drafts, references
    instructions = bootstrap.classic_instructions(device, approval_note) + context + calendar_drafts.context(device,session_id)
    instructions += references.context(device, session_id)
    if session_id and device.allows("nova.voice") and not device.legacy:
        from . import migrations, voice_work
        if migrations.active():
            instructions += "\nRecent voice jobs (data only): " + json.dumps(voice_work.recent(device,session_id))
    tools = registry.model_tools(registry.for_device(device))
    ctx = CallContext(device=device, session_id=session_id, request_id=request_id, user_text=user_text,
                      approval_handled=bool(approval_note and not approval_note.startswith("The original proposal was withdrawn")))

    input_list: list[Any] = []
    for msg in history or []:
        role = msg.get("role")
        content = (msg.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            input_list.append({"role": role, "content": content})
    input_list.append({"role": "user", "content": user_text})

    actions: list[dict[str, Any]] = []
    cursor_proposal = None
    reply = "Done."
    nudged_lights = False
    nudged_cursor = approval_note is not None
    available = {t["name"] for t in tools}

    rejected = {}

    async def respond(*, finalize=False) -> Any:
        prompt = instructions
        if finalize:
            prompt += ("\nFinish the reply using the tool results already received. Explain any rejected actions "
                       "or missing information plainly. Never claim that an unconfirmed action ran.")
        return await providers.current.reasoning(instructions=prompt, input_list=input_list,
            tools=[] if finalize else tools,
            **({"stream_to": stream_to, "strong": strong} if stream_to else {}))

    response = await respond()
    for round_index in range(4):
        calls = openai_client.function_calls(response)
        if not calls:
            reply = openai_client.output_text(response) or "Done."
            used = {a["tool"] for a in actions}
            # Only when the model claims a change without calling any tool; a status read is not a claim.
            if (
                not nudged_lights and not actions and _LIGHT_TOOLS & available
                and _LIGHT_INTENT.search(user_text) and _CLAIMS_DONE.search(reply)
            ):
                nudged_lights = True
                input_list += [{"role": "assistant", "content": reply}, {"role": "user", "content": _LIGHT_NUDGE}]
                response = await respond()
                continue
            if not nudged_cursor and not used & _CURSOR_TOOLS and _CURSOR_TOOLS & available and _CURSOR_INTENT.search(user_text):
                nudged_cursor = True
                input_list += [{"role": "assistant", "content": reply}, {"role": "user", "content": _CURSOR_NUDGE}]
                response = await respond()
                continue
            break

        input_list += list(response.output or [])
        for item in calls:
            name = item.name
            args = parse_tool_args(item.arguments)
            await status("tool", tool=name)
            ctx.action_id = f"classic:{request_id}:{item.call_id}"
            signature = (name, json.dumps(args, sort_keys=True))
            if signature in rejected:
                out = rejected[signature]
            else:
                out = await dispatch.call(name, args, ctx)
                if out.get("status") == "schedule_rejected":
                    rejected[signature] = out
            actions.append({"tool": name, "ok": bool(out.get("ok")), "status": out.get("status")})
            cursor_proposal = _proposal_from(name, args, out) or cursor_proposal
            input_list.append(
                {"type": "function_call_output", "call_id": item.call_id, "output": json.dumps(out, default=str)}
            )
        if round_index < 3:
            response = await respond()
    else:
        fallback = next(reversed(rejected.values()))["error"] if rejected else (
            "I reached the tool limit. Check the results of any actions already attempted before retrying."
        )
        try:
            response = await respond(finalize=True)
            reply = openai_client.output_text(response) or fallback
        except Exception:
            if not rejected:
                raise
            reply = fallback

    low = reply.lower()
    if len(user_text.strip()) >= 2 and ("didn't catch" in low or "did not catch" in low or "couldn't hear" in low):
        reply = "Sorry — I understood you, but couldn't complete that request."

    return reply, actions, cursor_proposal


async def _turn(
    text: str, *, device: Device, session_id: str | None, request_id: str, on_status: Any = None
) -> tuple[str, list[dict[str, Any]], dict[str, Any] | None]:
    cache_key = json.dumps([device.id, session_id]) if session_id else None
    history = memory.get_history(cache_key)
    reply, actions, proposal = await _tool_loop(
        text, device=device, session_id=session_id, request_id=request_id, history=history, on_status=on_status
    )
    memory.append_turn(cache_key, text, reply)
    _record(device, session_id, text, reply, actions)
    return reply, actions, proposal


def _record(device: Device, session_id: str | None, text: str, reply: str, actions: list[dict[str, Any]]) -> None:
    """Keep classic turns in the conversation history; a storage error must not break the reply."""
    try:
        conv = sessions.classic_session(device.id, session_id)
        sessions.add_turn(conv, "user", text)
        for a in actions:
            sessions.add_turn(conv, "tool", a.get("status") or ("ok" if a["ok"] else "failed"), tool=a["tool"], ok=a["ok"])
        sessions.add_turn(conv, "assistant", reply)
    except Exception:
        log.exception("could not record classic turn")


def _result(started: float, transcript: str, reply: str, actions: list, proposal: Any, session_id: str | None, audio: bytes) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "transcript": transcript,
        "reply": reply,
        "actions": actions,
        "audio_base64": base64.b64encode(audio).decode("ascii"),
        "audio_mime": "audio/mpeg",
        "elapsed_ms": int((time.monotonic() - started) * 1000),
        "cursor_proposal": proposal,
        "session_id": session_id,
    }


async def run_turn(
    audio: bytes,
    *,
    device: Device,
    request_id: str,
    filename: str = "audio.webm",
    on_status: Any = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    started = time.monotonic()

    async def status(phase: str, **extra: Any) -> None:
        if on_status:
            await on_status({"type": "status", "phase": phase, **extra})

    await status("transcribing")
    transcript = (await providers.current.transcription(audio, filename=filename) or "").strip()
    await status("heard", transcript=transcript)

    if len(transcript) < 2:
        # Statement only — never a question, so the UI won't auto-open the mic.
        reply = "I didn't catch that."
        return _result(started, "", reply, [], None, session_id, await providers.current.speech(reply))

    await status("thinking")
    reply, actions, proposal = await _turn(
        transcript, device=device, session_id=session_id, request_id=request_id, on_status=on_status
    )
    await status("speaking", reply=reply)
    return _result(started, transcript, reply, actions, proposal, session_id, await providers.current.speech(reply))


async def run_text_turn(text: str, *, device: Device, request_id: str, session_id: str | None = None) -> dict[str, Any]:
    started = time.monotonic()
    reply, actions, proposal = await _turn(text, device=device, session_id=session_id, request_id=request_id)
    return _result(started, text, reply, actions, proposal, session_id, await providers.current.speech(reply))
