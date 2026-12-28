import asyncio
import json
import time
from types import SimpleNamespace

import pytest

from app import (
    approvals,
    devices,
    jobs,
    live,
    live_delegation,
    migrations,
    tools,
    v2,
    voice_executor,
    voice_work,
)


@pytest.fixture
def phone():
    migrations.apply()
    return devices.enroll("phone", ["*"])[0]


def submit(phone, text="Turn on the bedroom lights.", span=1):
    return voice_work.submit(phone, "thread", "call", str(span), span, text)


def state(key):
    with jobs.transaction(False) as db:
        return dict(db.execute(voice_work.SELECT + "WHERE w.id=?", (key,)).fetchone())


@pytest.mark.asyncio
async def test_overlap_automatic_delivery_and_reconnect(phone, monkeypatch):
    started = asyncio.Event()
    release = asyncio.Event()
    calls = []

    async def lights(args, ctx):
        calls.append(ctx.action_id)
        return dict(available=True, lights_on=2, lights_total=2)

    async def rooms(args, ctx):
        started.set()
        await release.wait()
        return [dict(id="bedroom", available=True, lights_on=2, lights_total=2)]

    monkeypatch.setitem(tools.HANDLERS, "set_room_lights", lights)
    monkeypatch.setitem(tools.HANDLERS, "get_rooms", rooms)
    key = submit(phone, "Are the bedroom lights on?")
    sent = []

    async def send(raw):
        sent.append(json.loads(raw))

    session = live.LiveSession("call", "live", phone)
    session.thread = "thread"
    session.ws = SimpleNamespace(send=send)
    session.delegations = live_delegation.Delegations(session)
    worker = asyncio.create_task(voice_work.supervisor())
    try:
        await asyncio.wait_for(started.wait(), 2)
        await session.handle(dict(type="input_audio_buffer.speech_started"))
        await session.handle(
            dict(
                type="session.input_transcript.delta",
                delta="Turn on the bedroom ",
                start_ms=10,
                end_ms=100,
            )
        )
        event = dict(
            type="session.delegation.created",
            offset_ms=110,
            delegation=dict(id="light", target="client"),
        )
        await session.handle(event)
        await session.handle(
            dict(
                type="session.input_transcript.delta",
                delta="lights.",
                start_ms=100,
                end_ms=180,
            )
        )
        await session.handle(dict(type="input_audio_buffer.speech_stopped"))
        await session.delegations.tick(time.monotonic() + 1)
        await session.handle(event)
        async with asyncio.timeout(3):
            while not calls:
                await asyncio.sleep(0.03)
        assert state(key)["status"] == "running"
        await session.delegations.tick(time.monotonic() + 2)
        assert not any(e["type"] == "session.commentary.append" for e in sent)
        await session._flush()
        await session.delegations.tick(time.monotonic() + 3)
        assert len(calls) == 1
        out = [e for e in sent if e["type"] == "session.commentary.append"]
        assert len(out) == 1 and out[0]["delegation_id"] == "light"
        await session.handle(
            dict(type="session.commentary.appended", client_event_id=out[0]["event_id"])
        )
        session.ws = None
        release.set()
        async with asyncio.timeout(3):
            while state(key)["status"] != "succeeded":
                await asyncio.sleep(0.03)
        session.conv_id = "replacement"
        session.ws = SimpleNamespace(send=send)
        session.delegations = live_delegation.Delegations(session)
        await session.delegations.tick(time.monotonic() + 5)
        assert sent[-1]["delegation_id"] is None and "2 of 2" in sent[-1]["content"]
        assert len([e for e in sent if e["type"] == "session.commentary.append"]) == 2
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)


@pytest.mark.asyncio
async def test_cancel_amend_and_fencing(phone, monkeypatch):
    key = submit(phone)
    assert submit(phone) == key
    work = voice_work.claim()
    other = devices.enroll("other", ["*"])[0]
    with jobs.transaction() as db:
        assert not voice_work.revise(db, other, key, 2)
        assert not voice_work.revise(db, phone, key, 1)
        new = voice_work.revise(db, phone, key, 2, "Remind me in 5 minutes to stretch")
        assert new and new != key
    await voice_work.run(work)
    assert state(key)["status"] == "canceled"
    await voice_work.run(voice_work.claim())
    assert state(new)["status"] == "succeeded"
    with jobs.transaction() as db:
        assert not voice_work.revise(db, phone, new, state(new)["revision"])
    assert v2.voice_result(new, phone)["result"].startswith("Reminder set")
    with pytest.raises(v2.HTTPException):
        v2.voice_result(new, other)


@pytest.mark.asyncio
async def test_lease_expiry_after_write_and_revocation(phone):
    key = submit(phone)
    work = voice_work.claim()
    with jobs.transaction() as db:
        voice_executor.seal(db, key)
        db.execute("UPDATE jobs SET lease=0 WHERE id=?", (key,))
    assert voice_work.claim() is None
    assert state(key)["status"] == "outcome_unknown"
    second = submit(phone, span=2)
    work = voice_work.claim()
    devices.revoke(phone.id)
    await voice_work.run(work)
    assert state(second)["status"] == "failed"


@pytest.mark.asyncio
async def test_parallel_proposals_do_not_cross_approve(phone):
    ids = []
    for i in range(2):
        ids.append(
            approvals.create(
                capability="propose_cursor_edit",
                args={"prompt": str(i)},
                read_back=str(i),
                device_id=phone.id,
                session_id="thread",
                request_id=str(i),
                ttl_seconds=60,
            )["id"]
        )
    assert approvals.pending_for(phone.id, "thread")["ambiguous"]
    assert all(approvals.get(k)["status"] == "pending" for k in ids)


@pytest.mark.parametrize(
    "text",
    [
        "Don't switch the bedroom lights off",
        "Turn on the lights if I'm home",
        "Did you turn on the bedroom lights?",
        "Remind me in 5 minutes to stretch and call Jake",
    ],
)
def test_uncertain_command_uses_reasoning(text):
    assert voice_executor.direct(text) is None


def test_home_revision_replay_and_scope(phone):
    from fastapi.testclient import TestClient

    from app import main

    other, token = devices.enroll("owner", ["*"])
    _, second = devices.enroll("second", ["*"])
    key = submit(other)
    path = "/api/v2/jobs/" + key
    headers = {"X-Assistant-Token": token, "Idempotency-Key": "one"}
    body = {"revision": 1, "instruction": "Turn off the bedroom lights."}
    client = TestClient(main.app)
    assert (
        client.get(path + "/result", headers={"X-Assistant-Token": second}).status_code
        == 404
    )
    assert (
        client.post(
            path + "/amend",
            headers={"X-Assistant-Token": second, "Idempotency-Key": "one"},
            json=body,
        ).status_code
        == 404
    )
    response = client.post(path + "/amend", headers=headers, json=body)
    assert response.status_code == 200
    new = response.json()["job_id"]
    assert new != key and state(key)["status"] == "canceled"
    assert (
        client.post(path + "/amend", headers=headers, json=body).json()
        == response.json()
    )
    headers["Idempotency-Key"] = "two"
    assert client.post(path + "/amend", headers=headers, json=body).status_code == 409
    headers["Idempotency-Key"] = "three"
    assert (
        client.post(
            "/api/v2/jobs/" + new + "/cancel", headers=headers, json={"revision": 1}
        ).json()["status"]
        == "success"
    )
    assert voice_work.claim() is None


def test_cancel_does_not_guess(phone):
    key = submit(phone)
    second = submit(phone, "Cancel that request.", 2)
    assert state(key)["status"] == "canceled"
    assert state(second)["status"] == "succeeded"
    a, b = submit(phone, span=3), submit(phone, span=4)
    cancel = submit(phone, "Cancel that request.", 5)
    assert state(cancel)["status"] == "failed"
    assert state(a)["cancelable"] and state(b)["cancelable"]


@pytest.mark.asyncio
async def test_confirmation_wait_does_not_block_new_work(phone, monkeypatch):
    call = SimpleNamespace(
        type="function_call",
        name="propose_cursor_edit",
        arguments=json.dumps({"prompt": "add a chart"}),
        call_id="1",
    )

    async def infer(*args):
        return SimpleNamespace(output=[call])

    monkeypatch.setattr(voice_executor, "infer", infer)
    from contextlib import nullcontext

    monkeypatch.setattr(voice_executor.openai_client, "_client", nullcontext)
    key = submit(phone, "Ask Cursor to add a chart")
    await voice_work.run(voice_work.claim())
    assert state(key)["result"].endswith("Should I go ahead?")
    pending = approvals.pending_for(phone.id, "thread")
    second = submit(phone, "Remind me in 4 minutes to stretch", 2)
    await voice_work.run(voice_work.claim())
    assert state(second)["status"] == "succeeded"
    assert approvals.get(pending["id"])["status"] == "pending"


@pytest.mark.asyncio
async def test_late_negation_and_replay(phone):
    session = live.LiveSession("call", "live", phone)
    session.thread = "thread"
    intake = live_delegation.Delegations(session)
    intake.transcript(
        dict(delta="Turn on the bedroom lights", start_ms=500, end_ms=900)
    )
    event = dict(offset_ms=900, delegation=dict(target="client", id="one"))
    await intake.created(event)
    intake.transcript(dict(delta=" unless I am asleep.", start_ms=1700, end_ms=2200))
    await intake.intake(time.monotonic() + 1)
    work = voice_work.claim()
    assert voice_executor.direct(work["instruction"]) is None
    await intake.created(event)
    assert not intake.pending


@pytest.mark.asyncio
async def test_recover_read_and_fence_old_worker(phone, monkeypatch):
    key = submit(phone, "Are the bedroom lights on?")
    stale = voice_work.claim()
    with jobs.transaction() as db:
        db.execute("UPDATE jobs SET lease=0 WHERE id=?", (key,))
    fresh = voice_work.claim()
    assert fresh["id"] == key and fresh["fence"] != stale["fence"]
    await voice_work.run(stale)
    assert state(key)["status"] == "running"

    async def fail(*args):
        raise TimeoutError

    monkeypatch.setitem(tools.HANDLERS, "get_rooms", fail)
    await voice_work.run(fresh)
    assert state(key)["status"] in ("failed", "outcome_unknown")


@pytest.mark.asyncio
async def test_new_proposal_during_interpretation(phone, monkeypatch):
    def propose(val):
        return approvals.create(
            capability="propose_cursor_edit",
            args={"prompt": val},
            read_back=val,
            device_id=phone.id,
            session_id="thread",
            request_id=val,
            ttl_seconds=60,
        )["id"]

    first = propose("first")

    async def interpret(text, pending):
        propose("second")
        return "approve"

    monkeypatch.setattr(approvals, "interpret", interpret)
    key = submit(phone, "Yes")
    await voice_work.run(voice_work.claim())
    assert state(key)["status"] == "outcome_unknown"
    assert approvals.get(first)["status"] == "pending"
    assert approvals.pending_for(phone.id, "thread")["ambiguous"]


@pytest.mark.asyncio
async def test_memory_waits_for_background_result(phone):
    from app import engine, sessions, threads

    thread = threads.select(phone)
    call = sessions.create("live", phone.id, thread=thread)
    sessions.add_turn(call, "user", "Remind me in 3 minutes to stretch")
    job = voice_work.submit(
        phone, thread, call, "d", 1, "Remind me in 3 minutes to stretch"
    )
    sessions.end(call, "closed")
    memory = sessions.claim_memory_job(time.time() + 100)
    await engine.process(memory)
    assert sessions.get(call)["memory_status"] == "pending"
    await voice_work.run(voice_work.claim())
    assert job in engine.transcript(call)
    assert job not in engine.transcript(call, user_only=True)


def test_resume_v5_with_pending_draft(phone, monkeypatch):
    with jobs.transaction() as db:
        db.execute("DROP TABLE voice_steps")
        db.execute("DROP TABLE voice_work")
        db.execute("DELETE FROM schema_migrations WHERE version=6")
        db.execute("CREATE UNIQUE INDEX only_draft ON action_drafts(device, thread)")
        jobs.create(
            db,
            phone.id,
            "calendar.write",
            "calendar_draft",
            "Calendar details",
            key="draft",
            status="awaiting_input",
        )
        db.execute(
            "INSERT INTO action_drafts VALUES('draft',?,'thread',1,?,'{}')",
            (phone.id, time.time() + 600),
        )
    migrations.marker().write_text('{"version":5,"state":"active"}')
    original = migrations.upgrade_voice

    def interrupt(db):
        original(db)
        raise InterruptedError

    monkeypatch.setattr(migrations, "upgrade_voice", interrupt)
    with pytest.raises(InterruptedError):
        migrations.apply()
    monkeypatch.setattr(migrations, "upgrade_voice", original)
    migrations.apply()
    migrations.apply()
    migrations.verify()
    with jobs.transaction() as db:
        assert db.execute("SELECT id FROM action_drafts").fetchone()[0] == "draft"
        jobs.create(
            db,
            phone.id,
            "calendar.write",
            "calendar_draft",
            "Calendar details",
            key="draft2",
            status="awaiting_input",
        )
        db.execute(
            "INSERT INTO action_drafts VALUES('draft2',?,'thread',1,?,'{}')",
            (phone.id, time.time() + 600),
        )


def test_polite_explicit_light_request_routes_directly():
    assert voice_executor.direct("Could you turn the bedroom lights OFF?") == (
        "set_room_lights",
        {"room_id": "bedroom", "on": False},
    )
    assert voice_executor.direct("Can you turn it off?") is None


@pytest.mark.asyncio
async def test_contextual_light_followup(phone, monkeypatch):
    from app import references, sessions, threads

    thread = threads.select(phone)
    call = sessions.create("live", phone.id, thread=thread)
    writes = []

    async def lights(args, ctx):
        writes.append(args)
        return dict(available=True, lights_on=2, lights_total=2, brightness_pct=60)

    async def rooms(args, ctx):
        return [dict(id="bedroom", lights_on=2, brightness_pct=50)]

    monkeypatch.setitem(tools.HANDLERS, "set_room_lights", lights)
    monkeypatch.setitem(tools.HANDLERS, "get_rooms", rooms)
    for i, text in enumerate(
        ("Can you turn my lights on?", "Make them a little brighter")
    ):
        sessions.add_turn(call, "user", text)
        voice_work.submit(phone, thread, call, str(i), i, text)
        await voice_work.run(voice_work.claim())
    assert writes == [
        {"room_id": "bedroom", "on": True},
        {"room_id": "bedroom", "on": True, "brightness_pct": 60},
    ]
    assert not references.recent(phone, "elsewhere")
    assert not references.recent(devices.enroll("other", ["*"])[0], thread)
    sessions.add_turn(call, "user", "How is the TV?")
    assert (
        voice_executor.contextual_lights("Turn it off", phone, thread, time.time())
        is None
    )


def test_scratch_that_only_stops_a_recent_current_request(phone):
    pending = submit(phone, "Compare my calendar")
    stop = submit(phone, "Scratch that.", 2)
    assert state(pending)["status"] == "canceled"
    assert state(stop)["status"] == "succeeded"
    previous = submit(phone, "Compare my calendar", 3)
    voice_work.submit(phone, "thread", "new-call", "other", 1, "Never mind")
    assert state(previous)["status"] == "queued"


def scripted(monkeypatch, *replies):
    """Drive the backend loop with fixed tool calls. An exception simulates a provider failure."""
    replies = iter(replies)

    async def infer(prompt, items, tools, client):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, str):
            return SimpleNamespace(output=[], text=reply)
        name, args = reply
        call = SimpleNamespace(name=name, arguments=json.dumps(args), call_id=name)
        return SimpleNamespace(output=[call], text="")

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(voice_executor, "infer", infer)
    monkeypatch.setattr(voice_executor.openai_client, "_client", Client)
    monkeypatch.setattr(voice_executor.openai_client, "function_calls", lambda r: r.output)
    monkeypatch.setattr(voice_executor.openai_client, "output_text", lambda r: r.text)


ADD = ("add_homework", {"title": "Essay", "course_code": "ENGL 1010", "due": "2027-01-05"})
LIGHTS_ON = ("set_room_lights", {"room_id": "bedroom", "on": True})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "second,status,remaining",
    [
        ({"ok": False, "error": "Room offline"}, "failed", "Room offline"),
        ({"ok": False, "question": "Which room?"}, "succeeded", "Which room?"),
        (RuntimeError("timeout"), "outcome_unknown", "unconfirmed"),
    ],
)
async def test_partial_request_reports_confirmed_step(
    phone, monkeypatch, second, status, remaining
):
    async def add(args, ctx):
        return {"id": 7, "title": args["title"]}

    async def lights(args, ctx):
        if isinstance(second, Exception):
            raise second
        return second

    monkeypatch.setitem(tools.HANDLERS, "add_homework", add)
    monkeypatch.setitem(tools.HANDLERS, "set_room_lights", lights)
    scripted(monkeypatch, ADD, LIGHTS_ON)
    key = submit(phone, "Add my essay, then fix the lights")
    await voice_work.run(voice_work.claim())
    row = state(key)
    assert row["status"] == status
    assert row["result"].startswith("Already done: add homework: Essay. Remaining: ")
    assert remaining in row["result"]


@pytest.mark.asyncio
async def test_explanation_survives_a_visual_that_cannot_start(phone, monkeypatch):
    async def full(args, ctx):
        return {"ok": False, "error": "Several visuals are already in progress"}

    phone = devices.enroll("drawer", ["nova.voice", "nova.visuals"])[0]
    monkeypatch.setitem(tools.HANDLERS, "create_visual", full)
    scripted(monkeypatch, ("create_visual", {"request": "How requests flow"}), "Requests go through the gateway.")
    key = submit(phone, "Explain how requests flow")
    await voice_work.run(voice_work.claim())
    row = state(key)
    assert row["status"] == "succeeded" and row["result"] == "Requests go through the gateway."


@pytest.mark.asyncio
async def test_provider_failure_after_confirmed_step(phone, monkeypatch):
    async def add(args, ctx):
        return {"id": 7, "title": args["title"]}

    monkeypatch.setitem(tools.HANDLERS, "add_homework", add)
    scripted(monkeypatch, ADD, RuntimeError("provider down"))
    key = submit(phone, "Add my essay, then fix the lights")
    await voice_work.run(voice_work.claim())
    row = state(key)
    assert row["status"] == "outcome_unknown"
    assert row["result"].startswith("Already done: add homework: Essay.")


@pytest.mark.asyncio
async def test_reads_and_success_are_not_reported_as_partial(phone, monkeypatch):
    async def rooms(args, ctx):
        return []

    async def add(args, ctx):
        return {"ok": False, "error": "Rejected"}

    monkeypatch.setitem(tools.HANDLERS, "get_rooms", rooms)
    monkeypatch.setitem(tools.HANDLERS, "add_homework", add)
    scripted(monkeypatch, ("get_rooms", {}), ADD)
    key = submit(phone, "Check the rooms, then add my essay")
    await voice_work.run(voice_work.claim())
    assert state(key)["result"] == "Rejected"

    async def saved(args, ctx):
        return {"id": 7, "title": args["title"]}

    monkeypatch.setitem(tools.HANDLERS, "add_homework", saved)
    scripted(monkeypatch, ADD, "Your essay is in Homework.")
    key = submit(phone, "Add my essay to Homework", span=2)
    await voice_work.run(voice_work.claim())
    assert state(key)["result"] == "Your essay is in Homework."


def test_partial_calendar_write_names_saved_parts():
    out = {
        "ok": False,
        "result": {
            "ok": False,
            "status": "partial",
            "completed": [{"role": "event", "start": "2027-01-05T10:00", "end": "2027-01-05T11:00"}],
        },
    }
    args = {"operation": "create", "title": "Call"}
    assert voice_executor.completed("calendar_direct", args, out) == [
        "calendar (create): event at 2027-01-05T10:00"
    ]
    assert not voice_executor.completed("calendar_direct", args, {"ok": False, "result": {"status": "awaiting_input"}})


def test_expired_lease_names_confirmed_steps(phone):
    key = submit(phone, "Add my essay, then fix the lights")
    voice_work.claim()
    with jobs.transaction() as db:
        db.execute("INSERT INTO voice_steps VALUES(?,1,'get_rooms','a','done')", (key,))
        db.execute("INSERT INTO voice_steps VALUES(?,2,'add_homework','b','done')", (key,))
        db.execute("INSERT INTO voice_steps VALUES(?,3,'set_room_lights','c','started')", (key,))
        voice_executor.seal(db, key)
        db.execute("UPDATE jobs SET lease=? WHERE id=?", (time.time() - 1, key))
    voice_work.claim()
    row = state(key)
    assert row["status"] == "outcome_unknown"
    assert row["result"].startswith("Already done: add homework. Remaining: Interrupted")


@pytest.mark.asyncio
async def test_late_correction_edits_the_finished_request(phone, monkeypatch):
    edits = []

    async def change(args, ctx):
        edits.append(args)
        return {"ok": True, "id": "r1", "at": "3 PM", "status": "scheduled"}

    monkeypatch.setitem(tools.HANDLERS, "change_reminder", change)
    first = submit(phone, "Remind me in 5 minutes to stretch")
    await voice_work.run(voice_work.claim())
    assert state(first)["status"] == "succeeded" and len(edits) == 1
    scripted(
        monkeypatch,
        ("control_voice_work", {"action": "amend", "id": first, "revision": 1, "instruction": "Remind me at 3"}),
        ("change_reminder", {"action": "edit", "id": "r1", "delay_minutes": 60, "title": "Stretch", "body": "Stretch"}),
        "It's set for three.",
    )
    key = submit(phone, "Actually, can you make it three?", span=2)
    await voice_work.run(voice_work.claim())
    row = state(key)
    assert row["status"] == "succeeded" and row["result"] == "It's set for three."
    assert len(edits) == 2


@pytest.mark.asyncio
async def test_settled_waits_for_a_running_request(phone):
    key = submit(phone, "Are the bedroom lights on?")
    work = voice_work.claim()
    waiting = asyncio.create_task(voice_work.settled(phone, "thread", key))
    await asyncio.sleep(0.15)
    assert not waiting.done()
    with jobs.transaction() as db:
        voice_work.finish(db, work, "succeeded", "Yes.")
    assert (await asyncio.wait_for(waiting, 2))["result"] == "Yes."
    assert (await voice_work.settled(phone, "thread", "missing")) is None


def remember(*facts_):
    from app import observations

    return [observations.add(t, kind="statement", source={})["id"] for t in facts_]


@pytest.mark.asyncio
async def test_one_request_forgets_every_named_memory(phone, monkeypatch):
    first, second = remember("I have a blue fish", "I own a kite")

    async def requested(*args):
        return True

    monkeypatch.setattr(approvals, "requested", requested)
    scripted(
        monkeypatch,
        ("forget_memory", {"id": first, "revision": 1}),
        ("forget_memory", {"id": second, "revision": 1}),
        "Both are set to be removed.",
    )
    key = submit(phone, "Forget both of those")
    await voice_work.run(voice_work.claim())
    assert state(key)["result"] == "Both are set to be removed."
    await jobs.reconcile()
    from app import facts

    assert not facts.search(phone)


@pytest.mark.asyncio
async def test_approved_forget_is_scheduled_not_unconfirmed(phone, monkeypatch):
    (fact,) = remember("I have a blue fish")
    answers = iter([False])

    async def requested(*args):
        return next(answers)

    async def interpret(text, pending):
        return "approve"

    monkeypatch.setattr(approvals, "requested", requested)
    monkeypatch.setattr(approvals, "interpret", interpret)
    scripted(monkeypatch, ("forget_memory", {"id": fact, "revision": 1}))
    submit(phone, "Forget the fish maybe")
    await voice_work.run(voice_work.claim())
    key = submit(phone, "Yes", span=2)
    await voice_work.run(voice_work.claim())
    row = state(key)
    assert row["status"] == "succeeded"
    assert row["result"] == "Set to be removed when this conversation ends."
