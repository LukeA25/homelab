import asyncio

import pytest

from app import approvals, dispatch, pipeline, tools
from app.devices import Device
from app.tools import CallContext

PHONE = Device("phone", "Phone", ("*",))
OTHER = Device("other", "Other", ("*",))


@pytest.fixture
def decisions(monkeypatch):
    import json
    from types import SimpleNamespace

    from app import routing

    async def run(purpose, invoke, **kw):
        return SimpleNamespace(output_text=json.dumps({"decision": responses.pop(0)}))

    responses = []
    monkeypatch.setattr(routing, "run", run)
    return responses


@pytest.fixture
def ran(monkeypatch, decisions):
    decisions.extend(["approve"] * 4)
    from app import devices

    devices.enroll("phone", ["*"])
    seen = []

    async def handler(args, ctx):
        seen.append(ctx.approval_id)
        return {"job": "started"}

    monkeypatch.setitem(tools.HANDLERS, "propose_cursor_edit", handler)
    return seen


def _request(device=PHONE, session="s1"):
    ctx = CallContext(device=device, session_id=session, request_id="r1")
    return asyncio.run(
        dispatch.call("propose_cursor_edit", {"prompt": "rename a variable"}, ctx)
    )


def settle(text, device=PHONE, session="s1"):
    return asyncio.run(pipeline.settle_pending_approval(text, device, session, "r2"))


def test_spoken_yes_from_same_conversation_runs_it(ran):
    out = _request()
    note = settle("yes please do")
    assert ran == [out["approval_id"]]
    assert "approved" in note


def test_yes_from_another_device_or_session_does_not_approve(ran):
    _request()
    assert settle("yes", device=OTHER) is None
    assert settle("yes", session="s2") is None
    assert ran == []


def test_unrelated_reply_keeps_request(ran, decisions):
    decisions[0] = "unrelated"
    out = _request()
    note = settle("actually what time is it")
    assert ran == [] and "pending" in note
    assert approvals.get(out["approval_id"])["status"] == "pending"
    settle("yes")
    assert ran == [out["approval_id"]]


def test_duplicate_request_keeps_one_approval(ran):
    first = _request()
    second = _request()
    assert first["approval_id"] == second["approval_id"]
    settle("yes")
    assert ran == [second["approval_id"]]


def test_distinct_proposal_expires_prior_request():
    def request(title):
        return approvals.create(
            capability="propose_cursor_edit",
            args={"prompt": title},
            read_back=title,
            device_id=PHONE.id,
            session_id="s1",
            request_id="r1",
            ttl_seconds=60,
        )

    first = request("Test")
    assert request("Test")["id"] == first["id"]
    assert approvals.get(first["id"])["status"] == "pending"
    assert request("Different event")["id"] != first["id"]
    assert approvals.get(first["id"])["status"] == "expired"


def test_owner_binding_and_revalidation(ran):
    from app import audit, devices

    devices.enroll("other", ["*"])
    req = _request()
    key = req["approval_id"]
    other = CallContext(OTHER, "s1", "r2")
    assert not asyncio.run(dispatch.resolve_and_run(key, "yes", "ui", other))["ok"]
    assert approvals.get(key)["status"] == "pending"
    with approvals._conn() as db:
        db.execute("UPDATE approvals SET args_json=?", ('{"prompt":"replacement"}',))
    settle("yes")
    assert not ran and approvals.get(key)["status"] == "expired"
    _request()
    devices.revoke("phone")
    settle("yes")
    assert not ran
    assert "rename a variable" not in str(audit.read_recent())


def test_modification_cannot_run_original(ran, decisions):
    decisions[0] = "modify"
    out = _request()
    assert "withdrawn" in settle("Yes but make it Friday")
    assert approvals.get(out["approval_id"])["status"] == "expired"
    assert ran == []


@pytest.mark.parametrize("choice", ["clarify", "unrelated", "unavailable"])
def test_uncertain_reply_does_not_execute_or_expire(ran, decisions, choice):
    decisions[0] = choice
    out = _request()
    settle("Which one?")
    assert not ran and approvals.get(out["approval_id"])["status"] == "pending"


def test_long_natural_reply_is_sent_to_interpreter(ran, decisions):
    out = _request()
    settle("Yeah, that's exactly what I asked for, go ahead and do it.")
    assert ran == [out["approval_id"]]


def test_decline_cannot_be_replayed(ran, decisions):
    decisions[0] = "decline"
    out = _request()
    settle("Actually, let's leave that alone")
    assert approvals.get(out["approval_id"])["status"] == "denied"
    assert settle("go ahead") is None and not ran
