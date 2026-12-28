"""Live voice sessions (GPT Live) with a server-side sideband.

The browser sends its WebRTC offer here. The gateway creates the session with
the OpenAI key, returns the answer SDP, and attaches to the session's sideband
WebSocket. All tool calls are executed here through dispatch (scopes,
approvals and audit apply exactly as for classic turns); the browser only
carries audio and captions and never sees a credential or a tool result.

The gateway also keeps the transcript, tracks usage and cost, and ends the
session after a stretch of silence or at the maximum length.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import os
import time
from collections import deque

from fastapi import HTTPException
from typing import Any

import httpx

from . import providers, approvals, audit, bootstrap, dispatch, ending, nova_config, registry, reqctx, sessions
from .config import settings
from .devices import Device
from .tools import CallContext, parse_tool_args

log = logging.getLogger("nova.live")

TURN_GAP_S = 0.7
FINAL_REPLY_GRACE_S = 1.25
_CHECKIN_FINISHED = re.compile(
    r"(?:^|[.!?]\s+)(?:done[,. ]+\s*)?(?:(?:your|the|this) )?"
    r"check[- ]?in (?:is |has been )?(?:now )?completed?\b",
    re.I,
)
TICK_S = 0.25
CLOSE_WAIT_S = 5.0
REATTACH_ATTEMPTS = 3

_ACTIVE: dict[str, "LiveSession"] = {}


class LiveError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _headers() -> dict[str, str]:
    key = settings()["openai_api_key"]
    if not key:
        raise LiveError(503, "Voice is not configured on the server")
    return {"Authorization": f"Bearer {key}"}


async def _create_remote(payload: dict[str, Any]) -> dict[str, Any]:
    url = f"{settings()['live_api_base']}/live/sessions"
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.post(url, json=payload, headers=_headers())
        except httpx.HTTPError as exc:
            raise LiveError(502, "Could not reach the voice service") from exc
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("error", {}).get("message") or "Voice connection failed"
        except ValueError:
            detail = "Voice connection failed"
        raise LiveError(resp.status_code if resp.status_code < 500 else 502, detail)
    return resp.json()


def _connect(live_id: str):
    """Open the sideband. Replaced in tests."""
    from websockets.asyncio.client import connect

    url = settings()["live_api_base"].replace("https://", "wss://", 1) + f"/live/sessions/{live_id}/attach"
    return connect(url, additional_headers=_headers(), max_size=4 * 1024 * 1024)


class LiveSession:
    def __init__(self, conv_id: str, live_id: str, device: Device):
        cfg = settings()
        self.conv_id = conv_id
        self.thread = conv_id
        self.next_update = 0.0
        self.live_id = live_id
        self.device = device
        self.idle_end_s = cfg["live_idle_end_s"]
        self.max_s = cfg["live_max_minutes"] * 60
        self.started = time.monotonic()
        self.last_activity = self.started
        self.warned_max = False
        self.closing = False
        self.close_reason: str | None = None
        self.finished = asyncio.Event()
        self.attached = asyncio.Event()
        self.ws: Any = None
        self.seen: deque[str] = deque(maxlen=512)
        self.buf = {"user": "", "assistant": ""}
        self.buf_at = 0.0
        self.approval_handled = False
        self.last_user_text: str | None = None
        self.tool_tasks: set[asyncio.Task] = set()
        self.delegations = None
        self.send_lock = asyncio.Lock()
        self.calls = 0
        self.thinking = False
        self.user_speaking = False
        self.intro_requested = False
        self.close_at = None
        self.playing = False
        self.checkin_finishing = False
        self.final_reply = False
        self.completed_by_phrase = False
        self.active_tools: dict[str, str] = {}
        self.last_tool: str | None = None
        self.usage_seen = False
        self.task: asyncio.Task | None = None

    # --- sideband plumbing -------------------------------------------------------

    async def send(self, event: dict[str, Any]) -> None:
        async with self.send_lock:
            if self.ws is not None:
                await self.ws.send(json.dumps(event))

    async def run(self) -> None:
        reqctx.device_id.set(self.device.id)
        reqctx.session_id.set(self.conv_id)
        reqctx.request_id.set(f"live-{self.conv_id}")
        ticker = asyncio.create_task(self._tick())
        reason = "sideband_lost"
        try:
            for attempt in range(REATTACH_ATTEMPTS + 1):
                try:
                    async with _connect(self.live_id) as ws:
                        self.ws = ws
                        self.attached.set()
                        async for raw in ws:
                            if await self.handle(json.loads(raw)):
                                reason = self.close_reason or "closed"
                                return
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    log.warning("live sideband %s dropped: %s", self.live_id, exc)
                finally:
                    self.ws = None
                if self.closing:
                    reason = self.close_reason or "closed"
                    return
                await asyncio.sleep(min(2 ** attempt, 5))
        finally:
            ticker.cancel()
            end_reason = self.close_reason or ("checkin_completed" if self.checkin_finishing else reason)
            await self._finalize(end_reason)

    async def close(self, reason: str) -> None:
        if self.closing:
            await asyncio.wait_for(self.finished.wait(), CLOSE_WAIT_S * 2 + 1)
            return
        self.closing = True
        await self._flush()
        self.close_reason = reason
        try:
            # Ending right after start: wait for the sideband so the remote session really stops.
            await asyncio.wait_for(self.attached.wait(), CLOSE_WAIT_S)
            await self.send({"type": "session.close"})
        except Exception as exc:
            log.warning("could not send session.close for %s: %s", self.live_id, exc)
        try:
            await asyncio.wait_for(self.finished.wait(), CLOSE_WAIT_S)
        except asyncio.TimeoutError:
            if self.task:
                self.task.cancel()

    async def _tick(self) -> None:
        while True:
            await asyncio.sleep(0.06 if self.delegations and self.delegations.pending else TICK_S)
            now = time.monotonic()
            if self.buf_at and now - self.buf_at >= TURN_GAP_S:
                await self._flush()
            if self.closing:
                continue
            if self.delegations:
                try:
                    await self.delegations.tick(now)
                except Exception:
                    log.exception("Live delegation update failed")
            # Bound a missing playback-stopped event without clipping an active transcript.
            if self.playing and now - self.last_activity > 15 and not self.buf_at:
                self.playing = False
            if (self.close_at is not None and now >= self.close_at
                    and not self.playing and not self.user_speaking and not self.buf_at
                    and not self.active_tools):
                self._finish_reply()
                continue
            busy = any(not t.done() for t in self.tool_tasks)
            if busy or self.user_speaking or self.thinking:
                self.last_activity = now
            elif now - self.last_activity >= self.idle_end_s:
                asyncio.create_task(self.close("idle"))
            elif (self.thread != self.conv_id and not self.thinking and not self.buf_at
                  and self.ws and now >= self.next_update and now-self.last_activity > 3):
                self.next_update = now + 5
                try:
                    from . import threads
                    update = await asyncio.to_thread(threads.next_update, self.device, self.thread)
                    if update:
                        await self._commentary(update)
                except Exception:
                    log.warning("Could not retrieve job update")
            if now - self.started >= self.max_s:
                asyncio.create_task(self.close("max_duration"))
            elif not self.warned_max and now - self.started >= self.max_s - 60:
                self.warned_max = True
                await self._commentary("Tell the user this conversation will end in about a minute.")

    async def _commentary(self, text: str) -> None:
        try:
            await self.send({"type": "session.commentary.append", "delegation_id": None, "content": text[:1800]})
        except Exception as exc:
            log.warning("commentary failed for %s: %s", self.live_id, exc)

    # --- events --------------------------------------------------------------------

    async def handle(self, event: dict[str, Any]) -> bool:
        """Process one sideband event. Returns True when the session is over."""
        eid = event.get("event_id")
        if eid:
            if eid in self.seen:
                return False
            self.seen.append(eid)
        kind = event.get("type")
        if kind == "session.delegation.created" and self.delegations:
            await self.delegations.created(event)
        elif kind == "session.commentary.appended" and self.delegations:
            self.delegations.ack(event.get("client_event_id"))
        elif kind == "session.input_transcript.delta":
            if self.delegations:
                self.delegations.transcript(event)
            await self._delta("user", event.get("delta") or "")
        elif kind == "input_audio_buffer.speech_started":
            self.user_speaking = True
            self._resume()
        elif kind == "input_audio_buffer.speech_stopped":
            self.user_speaking = False
            self.last_activity = time.monotonic()
        elif kind == "output_audio_buffer.started":
            self.playing = True
            self.last_activity = time.monotonic()
        elif kind == "output_audio_buffer.cleared":
            self.playing = False
        elif kind == "session.output_transcript.delta":
            if self.delegations and not self.delegations.pending:
                self.delegations.fragments.clear()
            await self._delta("assistant", event.get("delta") or "")
            if self._is_final(self.buf["assistant"].strip()):
                self.final_reply = True
        elif kind == "output_audio_buffer.stopped":
            self.playing = False
            self.last_activity = time.monotonic()
            if self.final_reply and not self.user_speaking and not self.active_tools:
                self._finish_reply()
        elif kind == "response.event" and not self.delegations:
            await self._backend(event.get("event") or {})
        elif kind == "session.usage.updated":
            usage = event.get("usage") or {}
            self.usage_seen = True
            sessions.set_usage(
                self.conv_id, int(usage.get("seconds") or 0),
                usage.get("active_seconds"), usage.get("paused_seconds"),
            )
        elif kind == "session.closed":
            return True
        elif kind == "error":
            err = event.get("error") or {}
            if self.delegations:
                self.delegations.ack(err.get("client_event_id"),False)
            audit.operation("live_error", live_session=self.live_id, error=err.get("message") or str(err)[:300])
        return False

    async def _delta(self, role: str, text: str) -> None:
        if not text:
            return
        if role == "user" and text.strip():
            self._resume()
        other = "assistant" if role == "user" else "user"
        if self.buf[other].strip():
            await self._flush()
        self.buf[role] += text
        self.buf_at = self.last_activity = time.monotonic()

    async def _flush(self) -> None:
        self.buf_at = 0.0
        for role in ("user", "assistant"):
            text, self.buf[role] = self.buf[role].strip(), ""
            if not text:
                continue
            sessions.add_turn(self.conv_id, role, text)
            if role == "assistant" and self._is_final(text):
                # Some peers omit the audio-stopped event. Allow buffered speech to finish.
                self.close_at = min(
                    self.close_at, time.monotonic() + FINAL_REPLY_GRACE_S
                )
            if role=="user" and getattr(self,"checkin",None):
                from . import invitations
                invitations.activate(self.checkin,self.device.id,self.thread)
            if role == "user":
                self.approval_handled = False
                self.last_user_text = text
                if not self.closing and await self._complete_checkin_phrase(text):
                    continue
                intent = ending.intent(text)
                wrap_up = (self.delegations and intent == "wrap_up"
                           and not approvals.pending_for(self.device.id, self.thread))
                if not self.closing and (intent == "explicit" or wrap_up):
                    self._arm_close()
                    continue
                if not self.delegations:
                    await self._settle_approval(text)

    def _resume(self):
        if not self.checkin_finishing:
            self.close_at = None
            self.final_reply = False
            self.last_user_text = None

    def _arm_close(self):
        if self.close_at is None:
            self.close_at = time.monotonic() + 12
            self.final_reply = False

    def _is_final(self, text):
        return bool(self.close_at is not None and text and
                    (not self.checkin_finishing or _CHECKIN_FINISHED.search(text)))

    async def _complete_checkin_phrase(self, text):
        from . import invitations
        card = getattr(self, "checkin", None)
        if not card or self.completed_by_phrase:
            return False
        ctx = CallContext(self.device, self.thread, self.conv_id, text,
                          action_id=f"checkin:{self.conv_id}:{card}")
        if not await invitations.complete_from_phrase(card, text, ctx):
            return False
        self.completed_by_phrase = True
        self.checkin_finishing = True
        self._arm_close()
        await self._commentary("The gateway completed this check-in on the user's request. "
                               "Say 'Check-in complete' and stop. Do not call any tool.")
        if not self.thinking and not self.delegations:
            await self.send({"type": "response.create"})
        return True

    async def _settle_approval(self, text: str) -> None:
        pending = approvals.pending_for(self.device.id, self.thread)
        if not pending:
            return
        from .pipeline import settle_pending_approval

        note = await settle_pending_approval(text, self.device, self.thread, self._request_id())
        if note:
            self.approval_handled = not note.startswith("The original proposal was withdrawn")
            sessions.add_turn(self.conv_id, "tool", note.splitlines()[0], tool="approval")
            await self._commentary("System update (from the gateway, not the user): " + note)

    def _finish_reply(self):
        if self.close_at is not None and not self.closing:
            self.close_at = None
            asyncio.create_task(self.close("checkin_completed" if self.checkin_finishing else "assistant_closed"))

    def _completion_matches_checkin(self, name, args, out):
        if (name != "change_schedule" or args.get("action") != "complete" or
                not out.get("ok") or not getattr(self, "checkin", None)):
            return False
        from . import notifications
        try:
            card = notifications.card(self.checkin, self.device)
        except HTTPException:
            return False
        return card["state"] == "completed" and card["interaction"] == args.get("id")

    def _request_id(self) -> str:
        self.calls += 1
        return f"live-{self.conv_id}-{self.calls}"

    async def _backend(self, inner: dict[str, Any]) -> None:
        kind = inner.get("type")
        if kind == "response.output_item.done" and (inner.get("item") or {}).get("type") == "function_call":
            if self.buf["user"].strip():
                await self._flush()
            task = asyncio.create_task(self._tool(inner["item"]))
            self.tool_tasks.add(task)
            task.add_done_callback(self.tool_tasks.discard)
        elif kind == "response.created":
            self.thinking = True
        elif kind in ("response.done", "response.completed", "response.failed"):
            self.thinking = False
        if kind == "response.done":
            usage = (inner.get("response") or {}).get("usage") or {}
            if usage:
                cached = (usage.get("input_tokens_details") or {}).get("cached_tokens") or 0
                sessions.add_backend_tokens(
                    self.conv_id, usage.get("input_tokens") or 0, cached, usage.get("output_tokens") or 0
                )

    async def _tool(self, item: dict[str, Any]) -> None:
        name = item.get("name") or ""
        args = parse_tool_args(item.get("arguments"))
        rid = self._request_id()
        reqctx.request_id.set(rid)
        ctx = CallContext(device=self.device, session_id=self.thread, request_id=rid, user_text=self.last_user_text,
                          approval_handled=getattr(self,"approval_handled",False))
        ctx.action_id = f"live:{self.conv_id}:{item.get('call_id') or rid}"
        self.active_tools[rid] = name
        try:
            if self.completed_by_phrase:
                out = {"ok": False, "status": "checkin_completed", "error": "The check-in is already complete. Confirm and finish."}
            else:
                out = await dispatch.call(name, args, ctx)
        except Exception as exc:
            out = {"ok": False, "error": str(exc)}
        finally:
            self.active_tools.pop(rid, None)
            self.last_tool = name
        sessions.add_turn(self.conv_id, "tool", out.get("status") or ("ok" if out.get("ok") else "failed"), tool=name, ok=bool(out.get("ok")))
        try:
            await self.send({
                "type": "response.item.create",
                "item": {"type": "function_call_output", "call_id": item.get("call_id"), "output": json.dumps(out, default=str)[:20000]},
            })
            if self._completion_matches_checkin(name, args, out):
                self.checkin_finishing = True
                self._arm_close()
            elif (name == "close_session" and out.get("ok") and
                  ctx.user_text == self.last_user_text and not self.user_speaking):
                self._arm_close()
            await self.send({"type": "response.create"})
        except Exception as exc:
            log.warning("could not return %s output for %s: %s", name, self.live_id, exc)

    async def _finalize(self, reason: str) -> None:
        try:
            await self._flush()
        except Exception:
            log.exception("final flush failed for %s", self.conv_id)
        for t in list(self.tool_tasks):
            t.cancel()
        if not self.usage_seen:
            # No usage report arrived: bill wall-clock time as active so the budget never undercounts.
            elapsed = int(time.monotonic() - self.started)
            sessions.set_usage(self.conv_id, elapsed, elapsed, 0)
        sessions.end(self.conv_id, reason)
        audit.operation("live_session_ended", live_session=self.live_id, reason=reason)
        _ACTIVE.pop(self.conv_id, None)
        self.finished.set()


def _tools(device: Device) -> list[dict[str, Any]]:
    return registry.model_tools(registry.for_device(device))


_STARTING = set()


def client_enabled(device):
    from contextlib import closing
    from . import store
    selected = os.getenv("NOVA_CLIENT_DELEGATION", "").split(",")
    if device.id in selected or "*" in selected:
        return True
    if "primary" in selected:
        with closing(store.connect("events.db", readonly=True)) as db:
            return bool(db.execute("SELECT 1 FROM push_primary WHERE id=1 AND device=?", (device.id,)).fetchone())
    return False


async def start(device: Device, sdp: str, **options):
    if device.id in _STARTING:
        raise LiveError(409, "Already connecting")
    _STARTING.add(device.id)
    try:
        return await _start(device, sdp, **options)
    finally:
        _STARTING.discard(device.id)


async def _start(device: Device, sdp: str, *, voice: str | None = None, checkin=None, thread_id=None) -> dict[str, Any]:
    if not isinstance(sdp, str) or not sdp.startswith("v=0"):
        raise LiveError(422, "Invalid SDP offer")
    budget = sessions.budget()
    if budget["blocked"]:
        audit.operation("live_refused", reason="budget", month_usd=budget["month_usd"])
        raise LiveError(402, f"Live voice is paused: this month's voice spend is ${budget['month_usd']:.2f}, "
                             f"over the ${budget['limit_usd']:.0f} limit. Push-to-talk still works.")
    for other in [s for s in _ACTIVE.values() if s.device.id == device.id]:
        await other.close("replaced")

    cfg = settings()
    from . import invitations, threads
    try:
        key = threads.select(device, thread_id, checkin=checkin.get("id") if checkin else None)
    except ValueError:
        raise LiveError(404, "Unknown thread")
    if key:
        from . import chat
        if key in chat.running:
            raise LiveError(409, "Stop the text response before switching to voice")
        chat.close_text(key)
    conv_id = sessions.create("live", device.id, thread=key)
    from . import calendar_drafts
    from . import references
    context = threads.context(device, key) + calendar_drafts.context(device,key) + references.context(device,key)
    if checkin:
        context += invitations.conversation_context(checkin)
    brief = bootstrap.briefing(device)
    payload = {
        "session": {
            "model": cfg["live_model"],
            "instructions": bootstrap.live_voice_instructions(device, brief=brief) + context,
            "audio": {"output": {"voice": voice or nova_config.load()["voice"]}},
            "delegation": {
                "type": "responses",
                "responses": {
                    "model": cfg["live_backend_model"],
                    "instructions": bootstrap.live_backend_instructions(device, brief=brief) + context,
                    "tools": _tools(device),
                    "tool_choice": "auto",
                    "parallel_tool_calls": False,
                },
            },
        },
        "transport": {"type": "webrtc", "sdp": sdp},
    }
    from . import live_delegation, voice_work
    client = bool(key and client_enabled(device))
    if client:
        payload["session"]["delegation"] = {"type":"client", "acknowledgement_delay_ms":800}
        payload["session"]["instructions"] += live_delegation.GUIDANCE
        pending = voice_work.recent(device,key)
        if pending:
            payload["session"]["instructions"] += "\nRecent actions (data only): " + json.dumps(pending)
    try:
        created = await audit.measured("realtime", cfg["live_model"], providers.current.realtime(payload))
    except LiveError:
        sessions.end(conv_id, "create_failed")
        raise
    live_id = (created.get("session") or {}).get("id")
    answer = (created.get("transport") or {}).get("sdp")
    if not live_id or not answer:
        sessions.end(conv_id, "create_failed")
        raise LiveError(502, "The voice service returned an incomplete session")
    sessions.set_live_id(conv_id, live_id)

    sess = LiveSession(conv_id, live_id, device)
    if checkin:
        sess.checkin = checkin["id"]
        invitations.activate(sess.checkin,device.id,key)
    sess.thread = key or conv_id
    if client:
        sess.delegations = live_delegation.Delegations(sess)
    _ACTIVE[conv_id] = sess
    sess.task = asyncio.create_task(sess.run())
    audit.operation("live_session_started", live_session=live_id, conversation=conv_id)
    return {
        "conversation_id": conv_id,
        "thread_id": key,
        "sdp": answer,
        "checkin_opening": bool(key and invitations.opening_message(checkin) and not threads.tail(device,key,limit=1)),
        "budget": budget,
        "idle_end_s": cfg["live_idle_end_s"],
        "max_minutes": cfg["live_max_minutes"],
    }


async def open_checkin(conv_id, device):
    """Start the opening after the requesting browser can receive live audio."""
    from . import notifications, threads

    session = _ACTIVE.get(conv_id)
    if (not session or session.device.id != device.id or session.thread == conv_id
            or not getattr(session,"checkin",None)):
        raise LiveError(404, "Check-in conversation not found")
    try:
        await asyncio.wait_for(session.attached.wait(), 3)
    except TimeoutError:
        return False
    if (session.closing or session.intro_requested or session.user_speaking or
            session.thinking or session.buf_at or session.ws is None or
            threads.tail(device,session.thread,limit=1)):
        return False
    card = notifications.card(session.checkin,device)
    if card["expired"] or card["decision"]:
        return False
    session.intro_requested = True
    await session.send({"type":"session.commentary.append","delegation_id":None,
                        "content":"The user chose to open this check-in in voice. Start with one short spoken sentence explaining the invitation using the card in your context. If it asks a question, ask it. Do not call tools. Then wait for an answer."})
    if session.delegations:
        return True
    if not session.closing and not session.user_speaking and not session.buf_at and not session.thinking:
        await session.send({"type":"response.create"})
        return True
    return False


async def end(conv_id: str, device: Device) -> bool:
    sess = _ACTIVE.get(conv_id)
    if sess is None or sess.device.id != device.id:
        return False
    await sess.close("checkin_completed" if sess.checkin_finishing else "user_ended")
    return True


def status(conv_id: str) -> dict[str, Any] | None:
    row = sessions.get(conv_id)
    if row is None:
        return None
    session = _ACTIVE.get(conv_id)
    return {
        "conversation_id": conv_id,
        "thread_id": session.thread if session else None,
        "device_id": row["device_id"],
        "active": session is not None,
        "checkin_finishing": bool(session and session.checkin_finishing),
        "closing": bool(session and session.closing),
        "checkin_closing": bool(session and session.checkin_finishing and session.closing),
        "checkin_replied": bool(session and session.checkin_finishing and session.final_reply),
        "thinking": bool(session and session.thinking),
        "active_tool": next(reversed(session.active_tools.values()), None) if session else None,
        "last_tool": session.last_tool if session else None,
        "ended_reason": row["end_reason"],
        "seconds": row["seconds"],
        "cost_usd": row["cost_usd"],
        "budget": sessions.budget(),
    }


async def shutdown() -> None:
    """Stop billing before the gateway exits: close every live session it holds."""
    await asyncio.gather(*(s.close("gateway_shutdown") for s in list(_ACTIVE.values())), return_exceptions=True)
