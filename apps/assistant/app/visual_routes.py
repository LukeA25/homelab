"""Home routes for visuals. Ownership and scopes are checked again in artifacts."""

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import Field

from . import approvals, artifacts, jobs, knowledge, v2
from .contracts import Contract

router = APIRouter(prefix="/api/v2/artifacts")


def owner(device=Depends(v2.principal)):
    if not device.allows("app.home") or not device.allows(artifacts.SCOPE):
        raise HTTPException(403, "Visual access required")
    return device


class Create(Contract):
    request: str = Field(min_length=3, max_length=2000)
    facts: str = Field(default="", max_length=8000)
    source: str | None = Field(default=None, max_length=40)
    thread: str | None = Field(default=None, max_length=64)


class Change(Contract):
    base: int = Field(ge=0)
    change: str = Field(min_length=2, max_length=2000)


def once(device, token, call, *parts):
    """One idempotency key queues one build."""
    receipt = "visual:" + token
    cached = jobs.begin_request(device.id, receipt, approvals.digest("visual", *parts))
    if cached is not None:
        if cached.get("status") in ("conflict", "outcome_unknown"):
            raise HTTPException(409, "Request already used")
        return cached
    try:
        result = call()
    except LookupError as exc:
        result = {"error": 404, "detail": str(exc)}
    except PermissionError as exc:
        result = {"error": 403, "detail": str(exc)}
    except ValueError as exc:
        result = {"error": 409, "detail": str(exc)}
    jobs.finish_request(device.id, receipt, result)
    if result.get("error"):
        raise HTTPException(result["error"], result["detail"])
    return result


@router.get("")
def index(thread: str | None = None, device=Depends(owner)):
    return artifacts.recent(device, thread, limit=100)


@router.post("")
def create(body: Create, device=Depends(owner), idempotency_key: str = Header(min_length=12, max_length=100)):
    thread = None
    if body.thread:
        with knowledge.connection() as db:
            if not db.execute("SELECT 1 FROM threads WHERE id=? AND device=?", (body.thread, device.id)).fetchone():
                raise HTTPException(404, "Conversation not found")
        thread = body.thread
    return once(device, idempotency_key, lambda: artifacts.submit(device, thread, body.request, facts=body.facts,
                source=body.source), body.model_dump(), None)


@router.get("/{key}")
def read(key: str, revision: int | None = None, device=Depends(owner)):
    try:
        found = artifacts.view(device, key, revision)
        artifacts.viewed(device, key)
        return found
    except LookupError as exc:
        raise HTTPException(404, str(exc))


@router.post("/{key}/revisions")
def revise(key: str, body: Change, device=Depends(owner),
           idempotency_key: str = Header(min_length=12, max_length=100)):
    with knowledge.connection() as db:
        row = db.execute("SELECT thread FROM artifacts WHERE id=? AND device=?", (key, device.id)).fetchone()
    return once(device, idempotency_key, lambda: artifacts.submit(device, row and row["thread"], body.change, artifact=key,
                base=body.base), key, body.model_dump())
