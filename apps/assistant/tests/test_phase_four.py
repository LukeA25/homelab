import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest

from app import (
    automations,
    devices,
    dispatch,
    event_runs,
    invitations,
    migrations,
    notifications,
    schedule,
    signals,
    tools,
    v2,
)


@pytest.fixture
def phone():
    migrations.apply()
    phone, _ = devices.enroll("phone", ["nova.automations", "app.home", "nova.memory"])
    with automations.connection(transaction=True) as db:
        notifications.schema(db)
    return phone


def iso(now):
    return datetime.fromtimestamp(now, UTC).isoformat()


def make(now, action="event", **kwargs):
    with automations.connection(transaction=True) as db:
        return schedule.modify(
            db, dict(action=action, title="Test", body="Review", **kwargs), "phone", now
        )["id"]


def row(key):
    with automations.connection() as db:
        return db.execute("SELECT * FROM personal_reminders WHERE id=?", (key,)).fetchone()


def test_clock_edges():
    zone = ZoneInfo("America/Chicago")
    assert schedule.resolve(date(2026, 3, 8), "02:30", zone).hour == 3
    assert schedule.resolve(date(2026, 11, 1), "01:30", zone).fold == 0
    start = date(2026, 12, 31)
    assert list(schedule.days(start, start, {"unit": "month", "every": 2})) == [start, date(2027, 2, 28)]


def test_travel_midnight_pending_and_stale(phone):
    now = datetime.fromisoformat("2026-12-21T23:30:00-06:00").timestamp()
    args = {"instruction": "Check twice", "unit": "day", "times": "08:00,18:00"}
    local = make(now, "repeat", **args)
    fixed = make(now, "repeat", zone="America/Chicago", **args)
    pending = make(now, "push")
    key = f"slot-{local}-2026-12-22-08:00"
    anchor = key.replace(local, fixed)
    before = row(key)["due"]
    with automations.connection(transaction=True) as db:
        assert schedule.change_zone(db, "America/New_York", now, now)
        assert not schedule.change_zone(db, "home", now, now)
        assert not schedule.change_zone(db, "home", now - 1, now)
    assert row(key)["due"] == before - 3600
    assert row(anchor)["due"] == before
    assert row(pending)["status"] == "queued"
    with automations.connection(transaction=True) as db:
        assert schedule.change_zone(db, "home", now + 5, now + 5)
        schedule.expand(db, now + 6)
    assert row(key)["due"] == before
    assert row(key[:-5] + "18:00")["due"] == before + 36000


@pytest.mark.parametrize("handler", ["notify", "reason"])
def test_weekly_override(phone, handler):
    now = datetime.fromisoformat("2026-12-18T12:00:00-06:00").timestamp()
    rule = make(
        now,
        "repeat",
        instruction="Weekly review",
        unit="week",
        times="10:00",
        start="2026-12-19",
        handler="weekly",
    )
    key = f"slot-{rule}-2026-12-19-10:00"
    later = key.replace("19-10", "26-10")
    sunday = row(key)["due"] + 86400
    with automations.connection(transaction=True) as db:
        schedule.modify(
            db, {"action": "move", "id": key, "at": iso(sunday), "handler": handler}, "phone", now
        )
        schedule.expand(db, now + 1)
    assert not event_runs.claim(sunday - 3600)
    assert row(key)["due"] == sunday
    assert row(later)["due"] == sunday + 6 * 86400
    assert bool(event_runs.claim(sunday)) == (handler == "reason")


def test_lease_cancel_budget_expiry(phone):
    now = time.time()
    key = make(now, handler="reason")
    with ThreadPoolExecutor(2) as pool:
        jobs = [j for j in pool.map(event_runs.claim, [now, now]) if j]
    assert len(jobs) == 1
    recovered = event_runs.claim(now + 151)
    result = event_runs.Decision(action="notify", at=None)
    event_runs.finish(jobs[0], result, now + 152)
    assert row(key)["status"] == "scheduled"
    make(now + 153, "cancel", id=key)
    event_runs.finish(recovered, result, now + 154)
    assert row(key)["status"] == "dismissed"
    key = make(now, handler="reason")
    for i in range(3):
        stamp = now + i * 90
        event_runs.finish(event_runs.claim(stamp), None, stamp)
    assert row(key)["status"] == "failed"
    key = make(now, expires=iso(now + 1))
    with automations.connection(transaction=True) as db:
        automations.enqueue(db, now + 2)
    assert row(key)["status"] == "expired"


@pytest.mark.asyncio
async def test_due_only_and_replay(phone):
    now = time.time()
    key = make(now, handler="reason", condition="focus_off", expires=iso(now + 600))
    called = []

    async def provider(job, data):
        called.append(job["id"])
        return {"action": "notify", "at": None}

    await event_runs.tick(provider)
    assert not called
    with automations.connection(transaction=True) as db:
        db.execute("INSERT INTO focus VALUES(1,0,?)", (now,))
        for _ in range(2):
            signals.record(db, phone, "focus", "release", now, now, enabled=False)
    await event_runs.tick(provider)
    await event_runs.tick(provider)
    assert called == [key]
    assert row(key)["status"] == "queued"


@pytest.mark.asyncio
async def test_submit_active_complete_race(phone, monkeypatch):
    now = time.time()
    key = make(now, "push", mode="conversation", follow_minutes=1)
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "fixture")
    calls = []

    async def send(self, url, **kwargs):
        calls.append(kwargs["json"])
        return httpx.Response(
            200, request=httpx.Request("POST", url), json={"delivered": 1, "failed": 0}
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", send)
    with automations.connection(transaction=True) as db:
        db.execute("INSERT INTO push_primary VALUES(1,'phone','fixture')")
        db.execute("INSERT INTO focus VALUES(1,1,?)", (now,))
    await notifications.release(None, UTC)
    assert not calls and not row("follow-" + key)
    with automations.connection(transaction=True) as db:
        db.execute("UPDATE focus SET enabled=0")
    await notifications.release(None, UTC)
    card = calls[0]["url"].split("=")[1]
    assert notifications.card(card, phone)["state"] == "pending"
    with automations.connection(transaction=True) as db:
        invitations.submitted(db, key, "phone", now)
        assert db.execute("SELECT repeats FROM invitations").fetchone()[0] == 1
        with pytest.raises(ValueError):
            invitations.decision(db, key, "other", "complete", now)
    invitations.activate(card, "phone", "th_1")
    assert not event_runs.claim(now + 65)
    job = event_runs.claim(now + 901)
    assert job["interaction"] == key
    with automations.connection(transaction=True) as db:
        invitations.decision(db, key, "phone", "complete", now + 902)
    event_runs.finish(job, event_runs.Decision(action="notify", at=None), now + 903)
    assert row("follow-" + key)["status"] == "cancelled"
    assert notifications.card(card, phone)["expired"]


@pytest.mark.asyncio
async def test_dispatch_and_home(phone):
    async def call(name, **args):
        result = await dispatch.call(
            name, args, tools.CallContext(phone, "thread", uuid4().hex, "Explicit test")
        )
        assert result["ok"], result
        return result["result"]

    rule = await call(
        "change_schedule",
        action="repeat",
        unit="month",
        every=2,
        times="08:00",
        title="Call",
        body="Call X",
        instruction="Call every two months",
    )
    assert rule["zone"] == "America/Chicago"
    assert (await call("inspect_schedule", id=rule["id"]))["rules"]
    await call("change_schedule", action="pause", id=rule["id"])
    assert v2.schedule_view(phone)["rules"][0]["state"] == "paused"
    await call("change_schedule", action="resume", id=rule["id"])
    await call("change_schedule", action="delete", id=rule["id"])
    assert not v2.schedule_view(phone)["rules"]


def test_job_signal_scoped(phone):
    from app import jobs

    with jobs.transaction() as db:
        job = jobs.create(db, phone.id, "nova.automations", "fixture", "Check")
    now = time.time()
    key = make(now, condition="job_succeeded", job_id=job["id"], expires=iso(now + 500))
    automations.queue_due()
    assert row(key)["status"] == "scheduled"
    with jobs.transaction() as db:
        jobs.change(db, job["id"], "succeeded")
    for _ in range(2):
        event_runs.claim(time.time())
        automations.queue_due()
    assert row(key)["status"] == "queued"


def test_budget_and_noop(phone):
    now = time.time()
    make(now, handler="reason")
    for depth in range(4):
        job = event_runs.claim(now)
        assert job["depth"] == depth
        event_runs.finish(job, event_runs.Decision(action="reason", at=iso(now + 90)), now)
        now += 91
    assert row(job["id"])["status"] == "scheduled"
    job = event_runs.claim(now)
    event_runs.finish(job, event_runs.Decision(action="skip", at=None), now)
    assert row(job["id"])["status"] == "completed"
    assert not v2.schedule_view(phone)["outbox"]


def test_contextual_slots_reconcile(phone):
    from app import automation_planner as planner
    from app import nova_config

    now = datetime.now(nova_config.zone())
    day = now.date().fromordinal(now.date().toordinal() + 1)
    rule = automations.change_rule(
        {"action": "add", "instruction": "Two nudges on gym days"},
        tools.CallContext(phone, None, None, "Gym"),
    )["id"]
    rules, plan = planner.inputs(day)
    items = [
        {
            "id": rule,
            "slot": i,
            "decision": "schedule",
            "at": datetime.combine(day, datetime.min.time(), now.tzinfo).replace(hour=h).isoformat(),
            "mode": "reminder",
            "title": "Gym",
            "body": "Bring bag",
        }
        for i, h in enumerate([8, 17])
    ]
    planner.validate(items, rules, day, now)
    for fingerprint, actions, expected in [
        ("gym", items, 2),
        ("skip", [{"id": rule, "decision": "cancel"}], 0),
    ]:
        attempt = planner.claim(str(day), fingerprint, now.timestamp(), nova_config.load())
        assert planner.reconcile(day, fingerprint, attempt, rules, plan, actions)
        assert len(automations.listing()["reminders"]) == expected


def test_defer_refuse_and_reconcile(phone):
    from app import sessions, threads

    now = time.time()
    key = make(now, mode="conversation", follow_minutes=1)
    with automations.connection(transaction=True) as db:
        invitations.submitted(db, key, phone.id, now)
        invitations.decision(db, key, phone.id, "defer", now, now + 120)
        invitations.decision(db, key, phone.id, "decline", now + 1)
        assert not db.execute(
            """SELECT 1 FROM personal_reminders JOIN event_details USING(id)
            WHERE interaction=? AND status='scheduled'""",
            (key,),
        ).fetchone()
    thread = threads.select(phone)
    sid = sessions.create("live", phone.id, thread=thread)
    key = make(now, mode="conversation", follow_minutes=1)
    with automations.connection(transaction=True) as db:
        invitations.submitted(db, key, phone.id, now)
        invitations.decision(db, key, phone.id, "discuss", now)
        db.execute("UPDATE invitations SET thread=? WHERE id=?", (thread, key))
    sessions.add_turn(sid, "user", "Mark this review complete.")
    sessions.end(sid, "close")
    invitations.reconcile(sid)
    assert row("follow-" + key)["status"] == "cancelled"


def test_outbox_edit_and_cancel(phone):
    now = time.time()
    key = make(now, "push", at=iso(now + 500))
    make(now + 5, "update", id=key)
    assert row(key)["status"] == "queued" and row(key)["due"] > now + 450
    make(now + 6, "cancel", id=key)
    assert v2.schedule_view(phone)["outbox"][0]["status"] == "cancelled"


def test_template_injection_only(phone):
    now = time.time()
    for name in ("morning", "evening", "weekly"):
        job = {"local_day": "2026-12-22", "expires": now + 900, "handler": name, "body": "Test"}
        data = event_runs.context(job, now, ["fixture"], ["goal"], ["entry"])
        assert data["template"] and data["calendar"] == ["fixture"]
        assert data["goals"] == ["goal"] and data["timeline"] == ["entry"]
    assert not v2.schedule_view(phone)["events"]


def test_followup_card_resumes_thread_and_cannot_be_hijacked(phone):
    from app import threads

    now = time.time()
    key = make(now, mode="conversation", follow_minutes=1)
    with automations.connection(transaction=True) as db:
        invitations.submitted(db, key, phone.id, now)
        for card, event in [("a" * 32, key), ("b" * 32, "follow-" + key)]:
            db.execute(
                "INSERT INTO reminder_cards(id,event,device,expires) VALUES(?,?,?,?)",
                (card, event, phone.id, now + 900),
            )
    thread = threads.select(phone, checkin="a" * 32)
    invitations.activate("a" * 32, phone.id, thread)
    assert threads.select(phone, checkin="b" * 32) == thread
    assert not invitations.linked_thread("b" * 32, "other")


def test_invalid_model_result_no_effect(phone):
    now = time.time()
    key = make(now, handler="reason")

    async def malformed(job, data):
        return {"action": "notify", "at": None, "tool": "run_shell"}

    asyncio.run(event_runs.tick(malformed))
    assert row(key)["status"] == "scheduled"
    assert not event_runs.claim(time.time())
    assert event_runs.claim(now + 35)["id"] == key
    assert not v2.schedule_view(phone)["outbox"]


@pytest.mark.asyncio
async def test_chat_reports_rejected_schedule_edit(phone, monkeypatch):
    import json
    from dataclasses import replace
    from types import SimpleNamespace

    from app import pipeline, providers

    attempts = []
    change = tools.HANDLERS["change_schedule"]

    async def tracked_change(args, ctx):
        attempts.append(args)
        return await change(args, ctx)

    async def model(*, tools, input_list, **kwargs):
        if not tools:
            outcome = json.loads(input_list[-1]["output"])
            assert outcome["status"] == "schedule_rejected"
            return SimpleNamespace(output=[], output_text=outcome["error"])
        return SimpleNamespace(output=[SimpleNamespace(
            type="function_call", name="change_schedule", arguments='{"action":"cancel","id":"missing"}',
            call_id=f"call-{len(input_list)}",
        )])

    monkeypatch.setitem(tools.HANDLERS, "change_schedule", tracked_change)
    monkeypatch.setattr(providers, "current", replace(providers.current, reasoning=model))
    reply, _, _ = await pipeline._tool_loop(
        "Cancel my test reminder", device=phone, session_id="thread", request_id="fixture-loop"
    )
    assert "Occurrence ID not found" in reply
    assert len(attempts) == 1


@pytest.mark.asyncio
async def test_reasoning_delay_and_expiry_use_server_clock(phone):
    before = time.time()
    result = await dispatch.call("change_schedule", {
        "action": "event", "title": "Test", "body": "Check my calendar and invite me",
        "handler": "reason", "mode": "conversation", "delay_minutes": 2,
        "expires_after_minutes": 30, "follow_minutes": 1, "at": "", "expires": "",
    }, tools.CallContext(phone, "thread", uuid4().hex, "Schedule in two minutes"))
    assert result["ok"], result
    event = row(result["result"]["id"])
    assert before + 120 <= event["due"] <= time.time() + 120
    assert event["expires"] - event["due"] == 1800
    assert not event_runs.claim(before)


@pytest.mark.parametrize("enabled,age,expected", [(0, 120, True), (0, 172800, False), (1, 120, False)])
def test_focus_condition_uses_current_state(phone, enabled, age, expected):
    now = time.time()
    due = now + 30
    key = make(now, handler="reason", at=iso(due), condition="focus_off", expires=iso(due + 60))
    with automations.connection(transaction=True) as db:
        db.execute("INSERT INTO focus VALUES(1,?,?)", (enabled, now - age))
    assert event_runs.claim(now) is None
    job = event_runs.claim(due + 1)
    assert bool(job) is expected
    if job:
        assert job["id"] == key
        assert event_runs.claim(due + 2) is None
    else:
        assert row(key)["status"] == "scheduled"
    assert event_runs.claim(due + 61) is None


@pytest.mark.asyncio
async def test_text_greeting_has_invite_context(phone, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace

    from app import chat, providers

    now = time.time()
    key = make(now, mode="conversation")
    card = "a" * 32
    with automations.connection(transaction=True) as db:
        invitations.submitted(db, key, phone.id, now)
        db.execute("INSERT INTO reminder_cards(id,event,device,expires) VALUES(?,?,?,?)",
                   (card, key, phone.id, now + 900))
    thread = chat.start(chat.Start(checkin=card), phone)["id"]
    assert chat.start(chat.Start(checkin=card), phone)["id"] == thread
    initial = chat.detail(thread, phone)["turns"]
    assert [(turn["role"], turn["text"]) for turn in initial] == [("assistant", "Test — Review")]

    seen = []

    async def model(*, instructions, **kwargs):
        seen.append(instructions)
        return SimpleNamespace(output=[], output_text="I invited you to review.")

    monkeypatch.setattr(providers, "current", replace(providers.current, reasoning=model))
    await chat.submit(thread, chat.Message(text="What's up?", token="greeting-fixture"), phone)
    if task := chat.running.get(thread):
        await task
    assert "say why NOVA sent this check-in" in seen[0] and '"body": "Review"' in seen[0]
    assert notifications.card(card, phone)["state"] == "active"
    await chat.submit(thread, chat.Message(text="Mark the check in as complete.",token="complete-fixture"), phone)
    if task := chat.running.get(thread):
        await task
    assert len(seen) == 1
    snapshot = chat.detail(thread, phone)
    assert snapshot["request"]["end_reason"] == "checkin_completed"
    assert snapshot["turns"][-1]["text"] == "Check-in complete."
    assert notifications.card(card, phone)["state"] == "completed"


@pytest.mark.asyncio
@pytest.mark.parametrize("words", ["Close this chat", "That's all I needed, thanks!"])
async def test_chat_closes_current_session_after_reply(phone, monkeypatch, words):
    from dataclasses import replace
    from types import SimpleNamespace
    from app import chat, providers

    owner, _ = devices.enroll("chat-owner", ["nova.voice", "nova.memory"])
    thread = chat.start(chat.Start(fresh=True), owner)["id"]

    async def model(*, tools, input_list, **kwargs):
        if input_list[-1].get("type") == "function_call_output":
            return SimpleNamespace(output=[], output_text="Goodbye.")
        assert any(t["name"] == "close_session" for t in tools)
        return SimpleNamespace(output=[SimpleNamespace(
            type="function_call", name="close_session", arguments="{}", call_id="close"
        )])

    monkeypatch.setattr(providers, "current", replace(providers.current, reasoning=model))
    await chat.submit(thread, chat.Message(text=words, token="close-fixture"), owner)
    if task := chat.running.get(thread):
        await task
    snapshot = chat.detail(thread, owner)
    assert snapshot["request"]["end_reason"] == "assistant_closed"
    assert snapshot["turns"][-1]["text"] == "Goodbye."
