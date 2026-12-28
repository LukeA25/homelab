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


@pytest.fixture
def homework_rows(monkeypatch, decisions):
    from app import devices, homework

    devices.enroll("phone", ["*"])
    deleted = []

    async def describe(args):
        return f'the MATH 2810 assignment "{args["id"]}"'

    async def delete(args, ctx):
        deleted.append((args["id"], ctx.approval_id))
        return {"deleted": args["id"]}

    monkeypatch.setitem(tools.DESCRIBE, "delete_homework", describe)
    monkeypatch.setitem(tools.HANDLERS, "delete_homework", delete)
    return deleted


def remove(text, key=76):
    ctx = CallContext(device=PHONE, session_id="s1", request_id="r1", user_text=text)
    return asyncio.run(
        dispatch.call("delete_homework", {"id": key, "target": "single assignment"}, ctx)
    )


def test_clear_delete_runs_once_without_asking(homework_rows, decisions):
    decisions.append("requested")
    out = remove("Delete the test assignment")
    assert out == {"ok": True, "result": {"deleted": 76}}
    assert len(homework_rows) == 1
    row = approvals.get(homework_rows[0][1])
    assert row["status"] == "executed" and row["resolved_via"] == "request"


@pytest.mark.parametrize("choice", ["unsure", "not a choice"])
def test_unclear_delete_asks_by_name_then_accepts_yeah(homework_rows, decisions, choice):
    decisions.extend([choice, "approve"])
    out = remove("Get rid of that one maybe")
    assert out["status"] == "approval_required" and not homework_rows
    assert out["read_back"] == 'Delete the MATH 2810 assignment "76"?'
    settle("Yeah")
    assert len(homework_rows) == 1


def test_delete_without_user_words_or_label_always_asks(homework_rows, decisions, monkeypatch):
    assert remove(None)["status"] == "approval_required"

    async def missing(args):
        raise RuntimeError("offline")

    monkeypatch.setitem(tools.DESCRIBE, "delete_homework", missing)
    assert remove("Delete it", 77)["status"] == "approval_required"
    assert not homework_rows


def test_only_personal_item_deletes_can_skip_the_question():
    from app import registry

    assert {c.name for c in registry.load().values() if c.ask == "unclear"} == {
        "delete_homework",
        "guitar_delete_song",
        "guitar_delete_playlist",
        "forget_memory",
    } == set(tools.DESCRIBE)


def test_reply_context_stops_at_the_reply(monkeypatch):
    from app import migrations, threads

    migrations.apply()
    from app import devices

    phone = devices.enroll("phone", ["*"])[0]
    turns = [
        dict(role="user", text="Yeah, delete that", ts=10),
        dict(role="assistant", text="Permanently delete that test?", ts=12),
        dict(role="user", text="Yeah", ts=14),
        dict(role="assistant", text="Confirmed.", ts=15),
    ]
    monkeypatch.setattr(threads, "tail", lambda *a, **k: turns)
    seen = approvals._conversation(phone.id, "s1", "Yeah", 0)
    assert [t["text"] for t in seen] == ["Yeah, delete that", "Permanently delete that test?"]
    # The reply may not be saved yet. Keep the question it answers.
    del turns[2:]
    assert approvals._conversation(phone.id, "s1", "Yeah", 0)[-1]["role"] == "assistant"
