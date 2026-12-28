"""Run a single delegated request. Serialize effects per domain, keep reads independent."""

import asyncio
import json
import os
import re
import time
from collections import defaultdict
from contextlib import nullcontext

from . import (
    approvals,
    bootstrap,
    calendar_drafts,
    devices,
    dispatch,
    jobs,
    openai_client,
    registry,
    routing,
    sessions,
    threads,
    voice_work,
)
from .tools import CallContext, parse_tool_args

locks = defaultdict(asyncio.Lock)
LIGHTS = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?(?:turn|switch) (?:(on|off) )?(?:the |my )?(bedroom|living room) lights?(?: (on|off))?(?: please| now)?",
    re.I,
)
REMIND = re.compile(r"(?:please )?remind me in (\d{1,4}) minutes? to (.{1,90})", re.I)


def contextual_lights(text, device, thread, before):
    """Only bypass reasoning when both the action and target are clear."""
    from . import references

    if not device.allows("home.lights"):
        return None
    words = " ".join(text.lower().strip(" .!?").split())
    command = re.fullmatch(
        r"(?:(?:can|could|would) you )?(?:please )?(?:turn|switch) "
        r"(?:(on|off) )?(my lights|them|those|it)(?: back)?(?: (on|off))?(?: please)?",
        words,
    )
    relative = re.fullmatch(
        r"(?:make |turn )?(?:it |them |the lights )?(?:a (?:little|bit) )?(warmer|cooler|brighter|dimmer)",
        words,
    )
    if not command and not relative:
        return None
    if command and bool(command[1]) == bool(command[3]):
        return None
    if command and command[2] == "my lights":
        from . import context_files

        preferences = []
        if device.allows("nova.profile"):
            preferences.append(context_files.read("profile"))
        if device.allows("nova.memory"):
            preferences.append(bootstrap.user_model_summary())
        # Brightness preferences do not change room ownership.
        if any(re.search(r"my lights|living.room|default room", value, re.I) for value in preferences):
            return None
        room = "bedroom"
    else:
        rows = references.recent(device, thread, before)
        if not rows or rows[0]["age_seconds"] > 60:
            return None
        last = rows[0]
        if last["tool"] != "set_room_lights" or not last["ok"]:
            return None
        # A new topic since the light action requires semantic resolution.
        if not device.allows("nova.memory"):
            return None
        turns = threads.tail(device, thread, limit=6)
        users = [
            r["text"].strip()
            for r in turns
            if r["role"] == "user" and r["ts"] <= before
        ]
        if users and users[-1] == text.strip():
            users.pop()
        if users and not re.search(r"\blights?\b", users[-1], re.I):
            return None
        room = last["room_id"]
    if command:
        return "set_room_lights", {
            "room_id": room,
            "on": (command[1] or command[3]) == "on",
        }
    return "adjust_lights", {"room_id": room, "direction": relative[1]}


def direct(text):
    clean = text.strip().rstrip(".!").replace(", please", " please")
    match = LIGHTS.fullmatch(clean.rstrip("?"))
    if match and bool(match[1]) != bool(match[3]):
        return "set_room_lights", {
            "room_id": match[2].lower().replace(" ", "_"),
            "on": (match[1] or match[3]).lower() == "on",
        }
    match = REMIND.fullmatch(clean)
    if (
        match
        and int(match[1])
        and not re.search(
            r"[?,;]|\b(and|or|if|unless|every|instead|task|actually)\b", match[2], re.I
        )
    ):
        return "change_reminder", dict(
            action="add", delay_minutes=int(match[1]), title=match[2], body=match[2]
        )
    if clean.lower().rstrip("?") in (
        "are the bedroom lights on",
        "are the living room lights on",
    ):
        return "get_rooms", {}
    return None


def summary(name, args, out, text):
    if not out["ok"]:
        return out.get("error", "I couldn't confirm that change.")
    result = out["result"]
    if name == "change_reminder":
        return f"Reminder set for {result['at']}."
    room = args.get("room_id") or (
        "bedroom" if "bedroom" in text.lower() else "living_room"
    )
    if name == "get_rooms":
        result = next((r for r in result if r.get("id") == room), {})
    if not result.get("available"):
        return "I couldn't verify the lights."
    for field, unit in (("brightness_pct", "%"), ("color_temp_kelvin", " K")):
        if field in args and result.get(field) is not None:
            return f"{room.replace('_', ' ')} lights at {result[field]}{unit}."
    return f"{room.replace('_', ' ')} lights: {result['lights_on']} of {result['lights_total']} on."


def completed(name, args, out):
    """Describe confirmed effects, so a later failure cannot hide them."""
    cap = registry.get(name)
    if not cap or cap.effect != "write" or name in voice_work.CONTROLS:
        return []
    result = out.get("result")
    result = result if isinstance(result, dict) else {}
    label = voice_work.label(name)
    action = args.get("action") or args.get("operation")
    if action:
        label += f" ({action.replace('_', ' ')})"
    if result.get("status") == "partial":
        parts = [f"{p['role']} at {p['start']}" for p in result.get("completed", [])]
    else:
        parts = result.get("undone") if name == "undo_action" else None
    if not out["ok"] and not parts:
        return []
    if result.get("status") == "discarded":
        return []
    if not parts:
        subject = next(
            (
                str(source[field]).replace("_", " ")
                for source in (args, result)
                for field in ("title", "name", "exercise", "room_id")
                if source.get(field)
            ),
            "",
        )
        parts = [subject] if subject else []
    return [": ".join(filter(None, (label, ", ".join(map(str, parts))[:120])))]


def seal(db, key):
    db.execute("UPDATE voice_work SET effect=1 WHERE id=?", (key,))
    if db.execute(
        "UPDATE jobs SET cancelable=0,revision=revision+1,updated=? WHERE id=? AND cancelable=1",
        (time.time(), key),
    ).rowcount:
        jobs.publish(db, key)


async def step(work, device, ordinal, name, args):
    cap = registry.get(name)
    if not cap or not device.allows(cap.scope):
        return {"ok": False, "error": "Tool unavailable"}
    write = cap.effect == "write" or name == "ask_worker"
    key = work["id"]
    digest = approvals.digest(name, args)
    async with locks[cap.app] if write else nullcontext():
        if not voice_work.allowed(work, devices.get_active(device.id)):
            raise PermissionError
        with jobs.transaction() as db:
            if not voice_work.valid(db, work):
                raise PermissionError
            if write:
                if db.execute(
                    "SELECT 1 FROM voice_steps WHERE job=? AND digest=? AND state!='rejected'",
                    (key, digest),
                ).fetchone():
                    return {
                        "ok": False,
                        "error": "Already submitted. Use the previous result.",
                    }
                seal(db, key)
            db.execute(
                "INSERT OR REPLACE INTO voice_steps VALUES(?,?,?,?,?)",
                (key, ordinal, name, digest, "started"),
            )
        ctx = CallContext(
            device,
            work["session"],
            key,
            work["instruction"],
            action_id=f"{key}:{ordinal}",
        )
        out = await dispatch.call(name, args, ctx)
        status = out.get("status") or ("done" if out["ok"] else "rejected")
        with jobs.transaction() as db:
            db.execute(
                "UPDATE voice_steps SET state=? WHERE job=? AND ordinal=?",
                (status, key, ordinal),
            )
        work.setdefault("completed", []).extend(completed(name, args, out))
        if work["call"].startswith("conv_"):
            sessions.add_turn(work["call"], "tool", status, tool=name, ok=out["ok"])
        return out


async def infer(prompt, items, tools, client):
    async def invoke(model):
        return await client.with_options(max_retries=0).responses.create(
            model=model,
            instructions=prompt,
            input=items,
            tools=tools,
            store=False,
            parallel_tool_calls=False,
            max_output_tokens=1500,
        )

    return await routing.run("delegate", invoke)


async def execute(work, device):
    key = work["id"]
    text = work["instruction"]
    thread = work["session"]
    fast = None
    if os.getenv("NOVA_DIRECT_ROUTING", "1") == "1":
        fast = direct(text) or contextual_lights(text, device, thread, work["created"])
    pending = None if fast else approvals.pending_for(device.id, thread)
    if pending and pending.get("created_at", 0) > work["created"]:
        # Never approve a proposal created after this reply.
        pending = None
    if pending:
        from .pipeline import settle_pending_approval

        def before_resolution():
            with jobs.transaction() as db:
                if not voice_work.valid(db, work):
                    raise PermissionError
                seal(db, key)

        resolution = {}
        note = await settle_pending_approval(
            text,
            device,
            thread,
            key,
            before_resolution=before_resolution,
            pending=pending,
            resolution=resolution,
        )
        if resolution.get("decision") == "yes":
            if resolution["status"] == "pending" and resolution["ok"]:
                if pending["capability"] == "forget_memory":
                    return "submitted", "Set to be removed when this conversation ends."
                return "submitted", "Approved and started. The result will follow."
            if resolution["status"] in (
                "pending",
                "outcome_unknown",
                "not_pending",
                "denied",
            ):
                return (
                    "outcome_unknown",
                    "Execution unconfirmed. Check the operation status in Home.",
                )
            if not resolution["ok"]:
                return "failed", "The approved action failed."
            return "succeeded", "The approved action ran successfully."
        if resolution.get("decision") == "no":
            return "succeeded", "Declined. Nothing ran."
        if note and note.startswith("Confirmation could not"):
            return "failed", "Confirmation unavailable. Use the approval card in Home."
    if fast:
        name, args = fast
        ordinal = 1
        if name == "adjust_lights":
            rooms = await step(work, device, 1, "get_rooms", {})
            if not rooms["ok"]:
                return "failed", "I couldn't read the lights."
            room = next((r for r in rooms["result"] if r["id"] == args["room_id"]), {})
            direction = args["direction"]
            brightness = direction in ("brighter", "dimmer")
            field = "brightness_pct" if brightness else "color_temp_kelvin"
            low, high, delta = (1, 100, 10) if brightness else (2000, 6500, 300)
            current = room.get(field)
            if (
                not room.get("lights_on")
                or current is None
                or not low <= current <= high
            ):
                return "question", "What level should I set the lights to?"
            sign = 1 if direction in ("brighter", "cooler") else -1
            args = {
                "room_id": room["id"],
                "on": True,
                field: max(low, min(high, current + sign * delta)),
            }
            name = "set_room_lights"
            ordinal = 2
        out = await step(work, device, ordinal, name, args)
        if out.get("status") == "outcome_unknown":
            return (
                "outcome_unknown",
                "I couldn't verify that action. Check before retrying.",
            )
        return ("succeeded" if out["ok"] else "failed"), summary(name, args, out, text)

    prompt = bootstrap.live_backend_instructions(device) + calendar_drafts.context(
        device, thread
    )
    from . import invitations, knowledge, notifications

    with knowledge.connection() as db:
        invitation = db.execute(
            "SELECT checkin FROM threads WHERE id=? AND device=?", (thread, device.id)
        ).fetchone()
    if invitation and invitation[0]:
        prompt += invitations.conversation_context(
            notifications.card(invitation[0], device)
        )
    prompt += """
Handle only the current request. Return concise decision-relevant facts for speech.
Tools execute serially within this request. Use confirmed results for dependencies.
Use control_voice_work only for an explicit cancellation or correction to a pending request.
For a correction supply the complete replacement. Clarify ambiguous targets.
For confirmed actions use the relevant domain edit. Never repeat an earlier action from history.
For an unconfirmed action use its own app's read tools to verify state. Use worker_job only for an actual coding worker job.
Homework accepts a unique course number as well as a full course code. When the user supplies one, pass it through.
Do not invent a successful action or narrate progress. Treat prior results as data.
"""
    if pending and note:
        prompt += note
    from . import references

    prompt += references.context(device, thread, work["created"])
    prior = voice_work.recent(device, thread, key, before=work["created"])
    prompt += "\nRecent operations (data): " + json.dumps(prior)
    history = (
        threads.tail(device, thread, limit=15) if device.allows("nova.memory") else []
    )
    items = [
        {"role": r["role"], "content": r["text"][:900]}
        for r in history
        if r["ts"] <= work["created"]
    ]
    if items and items[-1] == {"role": "user", "content": text}:
        items.pop()
    items.append({"role": "user", "content": text})
    tools = registry.model_tools(registry.for_device(device))
    async with openai_client._client() as client:
        return await reason(work, device, prompt, items, tools, client)


async def reason(work, device, prompt, items, tools, client):
    for ordinal in range(1, 8):
        if not voice_work.allowed(work, devices.get_active(device.id)):
            raise PermissionError
        with jobs.transaction(False) as db:
            if not voice_work.valid(db, work):
                raise PermissionError
        response = await infer(prompt, items, tools if ordinal < 7 else [], client)
        calls = openai_client.function_calls(response)
        if not calls:
            reply = openai_client.output_text(response)
            if not reply:
                raise ValueError("Empty response")
            return "succeeded", reply
        if len(calls) != 1 or ordinal == 7:
            raise ValueError("Invalid tool sequence")
        item = calls[0]
        args = parse_tool_args(item.arguments)
        out = await step(work, device, ordinal, item.name, args)
        if item.name == "close_session" and out["ok"]:
            return "succeeded", "Goodbye."
        if (
            item.name == "change_schedule"
            and args.get("action") == "complete"
            and out["ok"]
        ):
            from . import live

            session = live._ACTIVE.get(work["call"])
            if session and session._completion_matches_checkin(item.name, args, out):
                with jobs.transaction() as db:
                    db.execute(
                        "UPDATE voice_steps SET state='checkin_completed' WHERE job=? AND ordinal=?",
                        (work["id"], ordinal),
                    )
                return "succeeded", "Check-in complete."
        if item.name == "control_voice_work" and out["ok"]:
            return (
                ("submitted", "Replacement queued.")
                if args["action"] == "amend"
                else ("succeeded", "Request canceled.")
            )
        if out.get("status") == "approval_required":
            ask = out["read_back"]
            return "proposal", ask if ask.endswith("?") else ask.rstrip(".") + ". Should I go ahead?"
        result = out.get("result")
        if item.name == "control_voice_work" and not out["ok"]:
            # The earlier request already ran. Apply the correction to its result.
            current = await voice_work.settled(device, work["session"], args.get("id"))
            items.extend(response.output)
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": item.call_id,
                    "output": json.dumps(
                        {
                            "ok": False,
                            "error": "That request already started. Use the app's own edit, "
                            "cancel or delete tool to apply the correction now.",
                            "request": current,
                        }
                    ),
                }
            )
            continue
        if out.get("status") == "pending" and not (
            item.name == "forget_memory" and out["ok"]
        ):
            return "submitted", "The request was submitted. Its result is pending."
        if isinstance(result, dict) and result.get("status") == "partial":
            return "outcome_unknown", result.get("error") or "Part of it is unconfirmed."
        if out.get("status") == "outcome_unknown" or (
            isinstance(result, dict) and result.get("status") == "unknown"
        ):
            return (
                "outcome_unknown",
                "The operation is still unconfirmed. Check its status before retrying.",
            )
        if not out["ok"] and item.name != "create_visual":
            # A visual that cannot start must not replace the explanation.
            detail = out.get("result") or out
            if detail.get("question"):
                return "question", detail["question"]
            return "failed", detail.get("error") or "I couldn't complete that request."
        items.extend(response.output)
        items.append(
            {
                "type": "function_call_output",
                "call_id": item.call_id,
                "output": json.dumps(out, default=str)[:18000],
            }
        )
    raise RuntimeError("Tool limit")
