import asyncio

import pytest

from app import approvals, dispatch, pipeline, tools
from app.devices import Device
from app.tools import CallContext

PHONE = Device("phone", "Phone", ("*",))
OTHER = Device("other", "Other", ("*",))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("yes", "yes"),
        ("Yes, send it.", "yes"),
        ("go ahead", "yes"),
        ("okay do it", "yes"),
        ("I approve.", "yes"),
        ("I confirm the request.", "yes"),
        ("I approve if it's tomorrow.", "other"),
        ("no", "no"),
        ("yes but wait", "no"),
        ("don't do that", "no"),
        ("not yet", "no"),
        ("what's the weather", "other"),
        ("yes and also turn off every light in the house and lock up for the night", "other"),
        ("", "other"),
    ],
)
def test_classify(text, expected):
    assert approvals.classify(text) == expected


@pytest.fixture
def ran(monkeypatch):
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
    return asyncio.run(dispatch.call("propose_cursor_edit", {"prompt": "rename a variable"}, ctx))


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


def test_unrelated_reply_cancels_the_request(ran):
    out = _request()
    note = settle("actually what time is it")
    assert ran == [] and "cancelled" in note
    assert approvals.get(out["approval_id"])["status"] == "expired"
    assert settle("yes") is None and ran == []


def test_newer_request_supersedes_older(ran):
    first = _request()
    second = _request()
    assert approvals.get(first["approval_id"])["status"] == "expired"
    settle("yes")
    assert ran == [second["approval_id"]]


def test_repeat_calendar_request_keeps_explicit_approval():
    def request(title):
        return approvals.create(
            capability="calendar_create", args={"title": title}, read_back=title,
            device_id=PHONE.id, session_id="s1", request_id="r1", ttl_seconds=60,
        )

    first = request("Test")
    assert request("Test")["id"] == first["id"]
    assert approvals.get(first["id"])["status"] == "pending"
    assert request("Different event")["id"] != first["id"]
    assert approvals.get(first["id"])["status"] == "expired"


def test_owner_binding_and_revalidation(ran):
    from app import devices, audit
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
