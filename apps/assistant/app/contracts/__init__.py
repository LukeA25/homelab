"""Internal and v2 wire contracts. Principals are constructed server-side."""
from enum import IntEnum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Resource(IntEnum):
    INTERACTIVE = 0
    TOOL = 1
    DEADLINE = 2
    REASONING = 3
    MAINTENANCE = 4


class Principal(Contract):
    kind: Literal["device", "service"]
    id: str
    scopes: tuple[str, ...]


class RequestContext(Contract):
    principal: Principal
    request_id: str
    correlation_id: str
    session_id: str | None = None
    event_id: str | None = None
    idempotency_key: str | None = None


class ActionError(Contract):
    code: str
    message: str
    retryable: bool = False


class ActionResult(Contract):
    status: Literal["success", "pending", "needs_approval", "conflict", "unavailable", "failed", "outcome_unknown"]
    request_id: str
    job_id: str | None = None
    approval_id: str | None = None
    result: dict | None = None
    error: ActionError | None = None

    @model_validator(mode="after")
    def check_reference(self):
        if self.status == "pending" and not self.job_id:
            raise ValueError("pending action requires job reference")
        if self.status == "needs_approval" and not self.approval_id:
            raise ValueError("missing approval")
        return self


State = Literal["queued", "running", "awaiting_input", "awaiting_approval", "retry_wait",
                "succeeded", "failed", "canceled", "outcome_unknown"]


class JobSnapshot(Contract):
    id: str
    title: str
    kind: str
    status: State
    revision: int
    created: float
    updated: float
    cancelable: bool
    reason: str | None = None
    progress: int | None = Field(None, ge=0, le=100)


class Interaction(Contract):
    id: str
    job_id: str
    summary: str
    expires_at: float
    revision: int


class EventSignal(Contract):
    version: Literal[1] = 1
    source: Literal["kuma", "location", "focus", "job", "calendar"]
    occurrence: str = Field(min_length=1, max_length=128)
    observed: float
    received: float
    principal: Principal
    payload: dict


class CapabilityDescriptor(Contract):
    name: str
    owner: str
    scope: str
    effect: Literal["read", "write"]
    policy: Literal["automatic", "approval", "forbidden"]
    parameters: dict
    availability: Literal["ready", "unavailable", "unknown"]


class DomainRef(Contract):
    """Stable link into the owning store. Never copies an app record."""
    owner: Literal["nova", "homework", "gym", "calendar", "learning"]
    kind: Literal["goal", "activity", "task", "commitment", "place", "visit", "event", "delivery"]
    id: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1)


class JobList(Contract):
    cursor: int = Field(ge=0)
    jobs: list[JobSnapshot]


class InteractionList(Contract):
    interactions: list[Interaction]


class CapabilityList(Contract):
    capabilities: list[CapabilityDescriptor]


class ProviderUsage(Contract):
    purpose: str
    model: str
    duration_ms: int = Field(ge=0)
    tokens: int | None = Field(None, ge=0)
    estimated_usd: float | None = Field(None, ge=0)
