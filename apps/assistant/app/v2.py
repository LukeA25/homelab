"""Versioned, device-owned status and interaction endpoints."""
import asyncio
import json
import os
import time
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import Field

from . import approvals, artifacts, auth, devices, dispatch, jobs, migrations, registry, reqctx
from .contracts import ActionError, ActionResult, CapabilityDescriptor, Contract, Interaction
from .contracts import JobSnapshot, JobList, CapabilityList, InteractionList
from .tools import CallContext

router = APIRouter(prefix="/api/v2")
authenticate = auth.require(home_session=True)


async def principal(device=Depends(authenticate)):
    if device.legacy:
        raise HTTPException(403, "An enrolled device is required")
    if not migrations.active():
        raise HTTPException(503, "Migration pending")
    return device


@router.get("/health")
def health():
    return {"ok": True, "api": 2}


def readiness():
    revision = os.getenv("NOVA_REVISION", "unknown")
    protocol = int(os.getenv("NOVA_PROTOCOL", "3"))
    engine = None
    if migrations.active():
        with jobs.transaction(False) as db:
            engine = db.execute("""SELECT * FROM service_heartbeats WHERE service IN ('engine','engine-held')
                                  ORDER BY updated DESC LIMIT 1""").fetchone()
    fresh = bool(engine and 0 <= time.time() - engine["updated"] < 30)
    compatible = bool(fresh and revision != "unknown" and engine["revision"] == revision
                      and engine["protocol"] == protocol == 3)
    held = bool(fresh and engine["service"] == "engine-held")
    return {"revision": revision, "protocol": protocol, "schema": migrations.VERSION if migrations.active() else 0,
            "engine_revision": engine["revision"] if engine else None, "engine_fresh": fresh,
            "compatible": compatible, "held": held, "ready": compatible and not held}


@router.get("/readiness")
def ready(device=Depends(authenticate)):
    return readiness()


@router.get("/capabilities", response_model=CapabilityList)
def capabilities(device=Depends(principal)):
    status = readiness()
    result = []
    for cap in registry.for_device(device):
        availability = "unknown"
        if cap.scope == "nova.automations" or cap.scope.startswith("calendar."):
            availability = "ready" if status["ready"] else "unavailable"
        result.append(CapabilityDescriptor(name=cap.name, owner=cap.app, policy=cap.policy,
            effect=cap.effect, scope=cap.scope, parameters=cap.parameters, availability=availability))
    return {"capabilities": result}


@router.get("/jobs", response_model=JobList)
def snapshot(device=Depends(principal)):
    approvals.expire_stale()
    return jobs.snapshot(device)


def visuals(device, sent, opened):
    """New live drawing states and requests to open a visual, as stream events."""
    out = []
    drawing = artifacts.arriving(device)
    for item in drawing:
        if sent.get(item["job"], "") != item["preview"]:
            sent[item["job"]] = item["preview"]
            out.append(("visual", {"job": item["job"], "id": item["id"]} | artifacts.drawn(item["preview"])))
    asked = artifacts.opened(device)
    if asked and asked["token"] != opened:
        out.append(("open-visual", {k: asked[k] for k in ("token", "id", "revision")}))
    return out, bool(drawing), asked["token"] if asked else opened


async def stream(request, device, cursor):
    heartbeat = 0
    sent, opened = {}, None
    draws = artifacts.allowed(device, []) and migrations.active()
    while not await request.is_disconnected():
        active = await asyncio.to_thread(devices.get_active, device.id, allow_legacy=device.legacy)
        if active != device:
            return
        if time.monotonic() >= heartbeat:
            if request.url.hostname == "nova.home.arpa":
                try:
                    if await authenticate(request, None, None) != device:
                        return
                except HTTPException:
                    return
            heartbeat = time.monotonic() + 15
            yield ": alive\n\n"
        batch = await asyncio.to_thread(jobs.replay, device, cursor)
        if batch is None:
            yield "event: reset\ndata: {}\n\n"
            return
        for cursor, item in batch:
            yield f"id: {cursor}\nevent: job\ndata: {json.dumps(item)}\n\n"
        busy = False
        if draws:
            events, busy, opened = await asyncio.to_thread(visuals, device, sent, opened)
            for name, item in events:
                yield f"event: {name}\ndata: {json.dumps(item)}\n\n"
        await asyncio.sleep(artifacts.FRAME if busy else 0.5 if draws else 1)


@router.get("/jobs/stream")
async def events(request: Request, cursor: int = 0, last_event_id: int | None = Header(None),
                 device=Depends(principal)):
    return StreamingResponse(stream(request, device, last_event_id if last_event_id is not None else cursor),
                             media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@router.get("/jobs/{key}", response_model=JobSnapshot)
def detail(key: str, device=Depends(principal)):
    if not jobs.owns(device, key):
        raise HTTPException(404, "Job not found")
    with jobs.transaction(False) as db:
        return jobs.public(db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone())


@router.get("/interactions", response_model=InteractionList)
def interactions(device=Depends(principal)):
    approvals.expire_stale()
    with jobs.transaction(False) as db:
        rows = db.execute("""SELECT j.*, a.read_back, i.expires FROM jobs j JOIN interactions i ON j.id=i.job_id
            JOIN approvals a ON a.id=i.id WHERE j.device=? AND j.status='awaiting_approval'""", (device.id,))
        return {"interactions": [Interaction(id=r["id"], job_id=r["id"], summary=r["read_back"],
                 revision=r["revision"], expires_at=r["expires"]) for r in rows if device.allows(r["scope"])]}


@router.get("/interactions/{key}", response_model=Interaction)
def interaction_detail(key: str, device=Depends(principal)):
    for card in interactions(device)["interactions"]:
        if card.id == key:
            return card
    raise HTTPException(404, "Interaction not found")


class Revision(Contract):
    revision: int = Field(gt=0)


class Amendment(Revision):
    instruction: str = Field(min_length=1, max_length=2000)


@router.post("/jobs/{key}/amend", response_model=ActionResult)
async def amend(key: str, body: Amendment, device=Depends(principal),
                idempotency_key: str = Header(min_length=1, max_length=128)):
    return await decide(device, key, body, idempotency_key, "amend")


@router.get("/jobs/{key}/result")
def voice_result(key: str, device=Depends(principal)):
    from . import voice_work
    with jobs.transaction(False) as db:
        row = db.execute(voice_work.SELECT+"WHERE w.id=?", (key,)).fetchone()
    if not row or not voice_work.allowed(row,device):
        raise HTTPException(404, "Job unavailable")
    return {"request":row["instruction"][:200], "result":row["result"]}


class Resolution(Revision):
    decision: Literal["yes", "no"]


async def decide(device, key, body, token, operation):
    from . import audit
    row = detail(key, device)
    receipt = "v2:" + token
    cached = jobs.begin_request(device.id, receipt, approvals.digest(operation, key, body.model_dump()))
    if cached is not None:
        if cached.get("status") in ("conflict", "outcome_unknown"):
            raise HTTPException(409, "Request already used or outcome unknown")
        return cached
    rid = reqctx.request_id.get()
    if not row["cancelable"] or row["revision"] != body.revision:
        result = ActionResult(status="conflict", request_id=rid, job_id=key,
                              error=ActionError(code="stale", message="Refresh job state"))
    elif row["kind"] == "voice_work" and operation in ("cancel","amend"):
        from . import voice_work
        with jobs.transaction() as db:
            updated = voice_work.revise(db, device, key, body.revision,
                                        body.instruction if operation=="amend" else None)
        result = ActionResult(status="success" if updated else "conflict",request_id=rid,job_id=updated or key)
    elif row["kind"] == "visual" and operation == "cancel":
        with jobs.transaction() as db:
            stopped = jobs.change(db, key, "canceled", revision=body.revision, reason="Canceled")
        result = ActionResult(status="success" if stopped else "conflict", request_id=rid, job_id=key)
    elif operation=="amend" or row["kind"] in ("voice_work", "visual"):
        result = ActionResult(status="conflict",request_id=rid,job_id=key)
    else:
        answer = body.decision if isinstance(body, Resolution) else "no"
        outcome = await dispatch.resolve_and_run(key, answer, "ui", CallContext(device, None, rid))
        status = outcome.get("status")
        if status == "executed" or (status == "denied" and answer == "no" and "read_back" in outcome):
            status = "success"
        elif status not in ("pending", "outcome_unknown", "failed"):
            status = "conflict"
        result = ActionResult(status=status, request_id=rid, job_id=key)
    if row["kind"]=="voice_work" and result.status=="conflict":
        jobs.finish_request(device.id,receipt,result.model_dump())
        raise HTTPException(409,detail(key,device))
    audit.operation("interaction", job_id=key, status=result.status)
    jobs.finish_request(device.id, receipt, result.model_dump())
    return result


@router.post("/jobs/{key}/cancel", response_model=ActionResult)
async def cancel(key: str, body: Revision, device=Depends(principal),
                 idempotency_key: str = Header(min_length=1, max_length=128)):
    return await decide(device, key, body, idempotency_key, "cancel")


@router.post("/interactions/{key}/resolve", response_model=ActionResult)
async def resolve(key: str, body: Resolution, device=Depends(principal),
                  idempotency_key: str = Header(min_length=1, max_length=128)):
    return await decide(device, key, body, idempotency_key, "resolve")


@router.get("/schedule")
def schedule_view(device=Depends(principal)):
    from . import automations, notifications, schedule
    if not device.allows("nova.automations") or not device.allows("app.home"):
        raise HTTPException(403, "Schedule access required")
    with automations.connection(transaction=True) as db:
        notifications.schema(db)
        return schedule.inspect(db,device.id)


class CheckinSetting(Contract):
    key: str = Field(max_length=40)
    value: str = Field(min_length=1, max_length=20)


def checkin_access(device=Depends(principal)):
    if not device.allows("nova.automations") or not device.allows("app.home"):
        raise HTTPException(403, "Check-in access required")
    return device


@router.get("/checkins")
def checkins(device=Depends(checkin_access)):
    from . import passes
    return passes.overview()


@router.post("/checkins")
async def change_checkin(body: CheckinSetting, device=Depends(checkin_access)):
    from . import passes
    if body.key not in passes.KEYS:
        raise HTTPException(422, "Unknown check-in setting")
    ctx = CallContext(device, None, reqctx.request_id.get())
    outcome = await dispatch.call("update_setting", {"key": body.key, "value": body.value,
                                                     "reason": "Changed in Home"}, ctx)
    if not outcome["ok"]:
        raise HTTPException(422, "That value was not accepted")
    return passes.overview()


class Practice(Contract):
    kind: Literal["morning", "weekly", "evening"]


@router.post("/checkins/practice")
async def practice_checkin(body: Practice, device=Depends(checkin_access)):
    outcome = await dispatch.call("practice_checkin", {"kind": body.kind},
                                  CallContext(device, None, reqctx.request_id.get()))
    if not outcome["ok"]:
        raise HTTPException(503, "Practice check-in unavailable. Try again.")
    return outcome["result"]


@router.get("/actions")
def recent_actions(device=Depends(principal)):
    from . import action_history
    if not device.allows("app.home"):
        raise HTTPException(403, "Home access required")
    return {"actions": action_history.listing(device)}


@router.post("/actions/{key}/undo")
async def undo_action(key: str, device=Depends(principal),
                      idempotency_key: str = Header(min_length=12, max_length=100)):
    ctx = CallContext(device, None, reqctx.request_id.get(), action_id="undo:" + idempotency_key)
    return await dispatch.call("undo_action", {"id": key}, ctx)
