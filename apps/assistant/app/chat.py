"""Durable text turns, scoped snapshots and resumable SSE for NOVA Home."""
import asyncio
import hashlib
import json
import sqlite3
import time
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import approvals, devices, ending, knowledge, notifications, pipeline, routing, sessions, threads, v2

router = APIRouter(prefix="/api/v2")
running = {}
closing = set()


async def member(device=Depends(v2.principal)):
    if not device.allows("nova.voice") or not device.allows("nova.memory"):
        raise HTTPException(403, "Voice and memory access required")
    return device


Member = Annotated[object, Depends(member)]


def owned(key, device):
    with knowledge.connection() as db:
        row = db.execute("SELECT * FROM threads WHERE id=? AND device=?", (key, device.id)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown thread")
        return dict(row)


class Start(BaseModel):
    fresh: bool = False
    checkin: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    token: str = Field(pattern="^[a-zA-Z0-9_-]{12,80}$")
    strong: bool = False


def validate_invitation(key, device):
    if not key:
        return
    card = notifications.card(key, device)
    if card["expired"] or card["decision"]:
        raise HTTPException(409, "Check-in closed")
    return card


@router.post("/threads")
def start(body: Start, device: Member):
    card = validate_invitation(body.checkin, device)
    from . import invitations
    key = threads.select(device, fresh=body.fresh, checkin=body.checkin)
    invitations.activate(body.checkin,device.id,key)
    if key and (opener := invitations.opening_message(card)):
        threads.add_checkin_opening(device, key, opener)
    return {"id":key}


@router.get("/threads")
def recent(device: Member):
    with knowledge.connection() as db:
        return [dict(r) for r in db.execute("""SELECT id,updated FROM threads
            WHERE device=? ORDER BY updated DESC LIMIT 30""", (device.id,))]


@router.get("/threads/{key}")
def detail(key: str, device: Member, before: int | None = None):
    row = owned(key, device)
    with knowledge.connection() as db:
        db.execute("BEGIN")
        state = db.execute("""SELECT c.token,c.state,s.end_reason FROM chat_requests c
                           JOIN sessions s ON s.id=c.session WHERE c.thread=? ORDER BY c.rowid DESC LIMIT 1""",
                           (key,)).fetchone()
        events = db.execute("SELECT max(seq) FROM chat_events WHERE thread=? AND token IS NOT ?",
                            (key, state[0] if state and state[1] == "running" else None)).fetchone()
        return dict(row, turns=threads.tail(device, key, before), cursor=events[0] or 0,
                    request=dict(state) if state else None)


def emit(db, key, token, payload):
    db.execute("INSERT INTO chat_events(thread,token,payload) VALUES(?,?,?)", (key, token, json.dumps(payload)))


def finish(key, token, sid, state, *, end_reason=None):
    with knowledge.connection(write=True) as db:
        now = time.time()
        if state != "done" or key in closing or end_reason:
            db.execute("""UPDATE sessions SET ended_at=?,end_reason=?,memory_status='pending',memory_next_at=?
                WHERE id=? AND ended_at IS NULL""",
                (now, end_reason or state, now, sid))
            closing.discard(key)
        db.execute("UPDATE chat_requests SET state=? WHERE thread=? AND token=?", (state, key, token))
        db.execute("DELETE FROM chat_events WHERE thread=? AND token=?", (key, token))
        emit(db, key, token, {"type": state})


def recover():
    with knowledge.connection() as db:
        pending = db.execute("SELECT thread,token,session FROM chat_requests WHERE state='running'").fetchall()
    for row in pending:
        finish(*row, "interrupted")


async def generate(device, key, body, sid, context, checkin):
    pending = []
    last = 0.

    async def publish(event):
        nonlocal last
        if event["type"] == "delta":
            pending.append(event["text"])
            if time.monotonic() - last < .10:
                return
        last = time.monotonic()
        if devices.get_active(device.id) != device:
            raise asyncio.CancelledError()
        with knowledge.connection(write=True) as db:
            if pending:
                emit(db, key, body.token, {"type":"delta", "text":"".join(pending)})
                pending.clear()
            if event["type"] != "delta":
                emit(db, key, body.token, event)

    state = "failed"
    end_reason = None
    try:
        choice = body.text.strip().casefold().rstrip(".!")
        if checkin and choice in {"yes", "no"} and not approvals.pending_for(device.id, key):
            card = notifications.respond(checkin, notifications.Intent(decision=choice), device)
            if card["mode"] == "question":
                if card["decision"] != choice:
                    raise ValueError("No confirmed check-in")
                with knowledge.connection(write=True) as db:
                    db.execute("UPDATE threads SET checkin=NULL WHERE id=?", (key,))
                sessions.add_turn(sid,"assistant","Intention recorded · " + choice)
                state = "done"
                return
        if checkin:
            from . import invitations
            from .tools import CallContext

            ctx = CallContext(device, key, sid, body.text, action_id=f"checkin:{sid}:{body.token}")
            if await invitations.complete_from_phrase(checkin, body.text, ctx):
                sessions.add_turn(sid, "assistant", "Check-in complete.")
                end_reason = "checkin_completed"
                state = "done"
                return
        if ending.intent(body.text) == "explicit":
            sessions.add_turn(sid, "assistant", "Goodbye.")
            end_reason = "assistant_closed"
            state = "done"
            return
        card_was_open = False
        if checkin:
            card = notifications.card(checkin, device)
            card_was_open = not card["expired"] and not card["decision"]
        reply, actions, _ = await pipeline._tool_loop(body.text, device=device, session_id=key,
            request_id=sid+"-"+body.token, context=context, stream_to=publish, on_status=publish, strong=body.strong)
        for action in actions:
            sessions.add_turn(sid, "tool", action.get("status") or "finished",
                              tool=action["tool"], ok=action["ok"])
        sessions.add_turn(sid, "assistant", reply)
        if card_was_open and any(a["tool"] == "change_schedule" and a["ok"] for a in actions):
            if notifications.card(checkin, device)["state"] == "completed":
                end_reason = "checkin_completed"
        if not end_reason and any(a["tool"] == "close_session" and a["ok"] for a in actions):
            end_reason = "assistant_closed"
        state = "done"
    except asyncio.CancelledError:
        state = "stopped"
    except Exception:
        # Provider errors can contain private text. Only publish the outcome.
        state = "failed"
    finally:
        try:
            finish(key, body.token, sid, state, end_reason=end_reason)
        finally:
            running.pop(key, None)


@router.post("/threads/{key}/turns")
async def submit(key: str, body: Message, device: Member):
    row = owned(key, device)
    digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    with knowledge.connection() as db:
        old = db.execute("SELECT digest,state FROM chat_requests WHERE thread=? AND token=?",
                         (key, body.token)).fetchone()
    if old:
        if old["digest"] != digest:
            raise HTTPException(409, "Request already used")
        return {"state": old["state"]}
    if key in running or not body.text.strip():
        raise HTTPException(409, "Wait for the previous turn or enter text")
    from . import live
    if device.id in live._STARTING:
        raise HTTPException(409, "Voice is connecting")
    for active in list(live._ACTIVE.values()):
        if active.device.id == device.id and active.thread == key:
            await active.close("text_switch")
    if key in running:
        raise HTTPException(409, "Generation in progress")
    from . import invitations
    context = threads.context(device, key)
    if row["checkin"]:
        card = notifications.card(row["checkin"],device)
        if not card["expired"] and not card["decision"]:
            context += invitations.conversation_context(card)
            invitations.activate(row["checkin"],device.id,key)
    sid = "conv_" + uuid.uuid4().hex[:16]
    now = time.time()
    try:
        with knowledge.connection(write=True) as db:
            db.execute("UPDATE threads SET updated=? WHERE id=?", (now, key))
            current = db.execute("""SELECT id FROM sessions JOIN thread_sessions ON session=id
                WHERE thread=? AND mode='text' AND ended_at IS NULL""", (key,)).fetchone()
            if current:
                sid = current["id"]
                db.execute("UPDATE sessions SET last_activity=? WHERE id=?", (now,sid))
            else:
                db.execute("""INSERT INTO sessions(id,device_id,mode,started_at,last_activity)
                    VALUES(?,?,'text',?,?)""", (sid,device.id,now,now))
                db.execute("INSERT INTO thread_sessions VALUES(?,?)", (sid,key))
            db.execute("INSERT INTO turns(session_id,ts,role,text) VALUES(?,?,'user',?)", (sid,now,body.text))
            db.execute("INSERT INTO memory_fts VALUES(?,'turn:user',?,?)", (body.text,sid,now))
            db.execute("INSERT INTO chat_requests VALUES(?,?,?,?,'running')", (key, body.token, digest, sid))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Generation in progress")
    running[key] = asyncio.create_task(generate(device, key, body, sid, context, row["checkin"]))
    await asyncio.sleep(0)  # Enter the cancellation handler before exposing Stop.
    return {"state": "running"}


def close_text(key):
    if key in running:
        closing.add(key)
        return
    with knowledge.connection() as db:
        ids = [r[0] for r in db.execute("""SELECT id FROM sessions JOIN thread_sessions ON session=id
            WHERE thread=? AND mode='text' AND ended_at IS NULL""", (key,))]
    for sid in ids:
        sessions.end(sid,"closed")


@router.post("/threads/{key}/close")
async def close(key: str, device: Member):
    owned(key,device)
    close_text(key)
    return {"ok": True}


@router.post("/threads/{key}/stop")
async def stop(key: str, device: Member):
    owned(key, device)
    if task := running.get(key):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    return {"ok": True}


@router.get("/threads/{key}/stream")
async def events(key: str, device: Member, request: Request, cursor: int = 0,
                 last_event_id: int | None = Header(None)):
    owned(key, device)

    async def follow(position):
        revalidate_at = 0
        while not await request.is_disconnected():
            if devices.get_active(device.id) != device:
                return
            if request.url.hostname == "nova.home.arpa" and asyncio.get_running_loop().time() >= revalidate_at:
                try:
                    if await v2.authenticate(request, None, None) != device:
                        return
                except HTTPException:
                    return
                revalidate_at = asyncio.get_running_loop().time() + 15
            with knowledge.connection() as db:
                rows = db.execute("""SELECT seq,payload FROM chat_events WHERE thread=? AND seq>?
                    ORDER BY seq LIMIT 128""", (key, position)).fetchall()
            for position, payload in rows:
                yield f"id: {position}\ndata: {payload}\n\n"
            if not rows:
                yield ": alive\n\n"
            await asyncio.sleep(.25 if key in running else 1)

    return StreamingResponse(follow(last_event_id or cursor), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


@router.get("/usage")
def usage(device: Member):
    return routing.report()


class Correction(BaseModel):
    revision: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=1000)


@router.get("/memory")
def memories(device: Member, q: str = ""):
    from . import facts
    return facts.search(device, q[:300])


@router.get("/memory/{key}")
def fact(key: str, device: Member):
    from . import facts
    with knowledge.connection() as db:
        try:
            return facts.view(db, key, device)
        except LookupError:
            raise HTTPException(404, "Memory unavailable")


@router.post("/memory/{key}/correct")
def correct(key: str, body: Correction, device: Member):
    from . import facts
    try:
        return facts.correct(key, body.revision, body.text, device)
    except (ValueError, LookupError):
        raise HTTPException(409, "Reload memory before editing")


@router.delete("/memory/{key}")
async def delete(key: str, revision: int, device: Member, confirm: str = Header(alias="X-Confirm-Deletion")):
    from . import facts, live
    if confirm != key:
        raise HTTPException(400, "Confirmation required")
    if live._ACTIVE or live._STARTING or running:
        raise HTTPException(409, "End active conversations before deleting")
    try:
        return facts.forget(key, revision)
    except (ValueError, LookupError):
        raise HTTPException(409, "Reload memory before deleting")
