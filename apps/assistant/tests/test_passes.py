import json
from datetime import datetime, timedelta

import pytest
import simulation
from app import (automations, dispatch, event_runs, evidence, invitations, notifications, nova_config, passes,
                 registry, schedule, tools)

QUIET = dict(action="quiet", reason="on_track", rationale="Fine.", sources=[], title="", body="", at=None)


def invite(source=None, **extra):
    return dict(action="invite", reason="open_question", rationale="A decision is open.",
                sources=[source] if source else [], title="Plan today", body="What fits today?", at=None) | extra


def answer(*replies):
    queue = list(replies)
    calls = []

    async def provider(kind, payload, feedback=None):
        calls.append((kind, payload, feedback))
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(reply, Exception):
            raise reply
        return reply(payload) if callable(reply) else reply

    provider.calls = calls
    return provider


def setting(**values):
    for key, value in values.items():
        nova_config.update(key, value, reason="test", evidence=None)


def reminder(key):
    with automations.connection() as db:
        return dict(db.execute("SELECT r.*,d.handler,d.result,d.condition,d.follow_minutes,d.attempts FROM "
                               "personal_reminders r JOIN event_details d USING(id) WHERE r.id=?", (key,)).fetchone())


def outbox():
    with automations.connection() as db:
        return [r[0] for r in db.execute("SELECT event FROM notifications WHERE status='queued'")]


def seed(world):
    with automations.connection(transaction=True) as db:
        passes.expand(db, world.now - 3600)


async def fire(world, provider, now=None):
    now = now or world.now + 1
    job = event_runs.claim(now)
    assert job, "nothing due"
    return job["id"], await passes.run(job, provider=provider, sources=world.sources, now=now)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", simulation.SCENARIOS)
async def test_fixture_contract(name):
    """Facts are bounded, sourced and identical on replay. The wrong action is still visible as wrong."""
    accept = simulation.SCENARIOS[name][4]

    def reply(payload):
        refs = [k.split(":", 1)[1].split("+")[0] for k in payload["flags"]]
        if "invite" in accept:
            return invite(refs[0] if refs else None)
        return QUIET if "quiet" in accept else dict(
            QUIET, action="later", reason="better_time",
            at=(datetime.fromisoformat(payload["window_ends"]) - timedelta(hours=3)).isoformat())

    result = await simulation.evaluate(name, answer(reply))
    assert result["ok"], result
    if name in ("goal at risk", "calendar conflict", "deadline does not fit", "unconfirmed plan"):
        assert result["flags"]
    elif result["kind"] != "weekly":
        assert not result["flags"], result["flags"]


@pytest.mark.asyncio
async def test_only_affected_facts_change():
    world = simulation.World("2026-02-11T08:00")
    simulation.on_track(world)
    before = await world.facts("morning")
    world.now += 600
    assert evidence.fingerprint(await world.facts("morning")) == evidence.fingerprint(before)
    world.event("Dentist", "09:30", "10:30")
    after = await world.facts("morning")
    assert after["goals"] == before["goals"] and after["homework"] == before["homework"]
    assert list(after["flags"].values()) == ["Linear Algebra overlaps Dentist"]
    assert evidence.fingerprint(after) != evidence.fingerprint(before)


@pytest.mark.asyncio
async def test_same_moment_in_another_zone_and_missing_scope():
    world = simulation.World("2026-02-11T23:30")
    simulation.on_track(world)
    with automations.connection(transaction=True) as db:
        db.execute("INSERT OR REPLACE INTO travel_zone VALUES(1,'America/New_York',?)", (world.now,))
    assert (await world.facts("evening"))["day"] == "2026-02-12"
    from dataclasses import replace
    world.phone = replace(world.phone, scopes=("planning.read",))
    facts = await world.facts("morning")
    assert facts["calendar"]["state"] == facts["homework"]["state"] == "not permitted"
    assert not facts["goals"] and not facts["calendar"]["events"] and "profile" not in facts
    assert facts["location"]["state"] == "unknown"


@pytest.mark.asyncio
async def test_pause_and_estimate_change_the_right_flag():
    world = simulation.World("2026-02-13T08:00")
    key = world.goal("Gym", 4, done=(3,), source="gym")
    world.event("Work", "09:00", "20:00")
    world.homework("Essay", "21:00", 30)
    assert set((await world.facts("morning"))["flags"]) == {"goal:goal:" + key}
    world.assignments[0]["estimateMinutes"] = 240
    world.pause(key, 0, 2)
    flags = (await world.facts("morning"))["flags"]
    assert set(flags) == {"deadline:homework:1"}


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,outcome,sent", [("preview", "preview", 0), ("on", "invite", 1)])
async def test_only_live_mode_notifies(mode, outcome, sent):
    world = simulation.World("2026-02-11T08:00")
    simulation.conflict(world)
    setting(morning_checkin=mode)
    seed(world)
    provider = answer(lambda p: invite(p["calendar"]["events"][0]["ref"], reason="conflict"))
    key, result = await fire(world, provider)
    assert result == outcome and len(outbox()) == sent
    assert reminder(key)["status"] == ("queued" if sent else "completed")
    # A second pass over the same occurrence finds nothing to do.
    assert event_runs.claim(world.now + 60) is None
    seed(world)
    assert len(outbox()) == sent
    entry = passes.overview()["recent"][0]
    assert (entry["mode"], entry["action"], entry["reason"]) == (mode, "invite", "conflict")


@pytest.mark.asyncio
async def test_quiet_is_a_recorded_decision():
    world = simulation.World("2026-02-11T08:00")
    simulation.on_track(world)
    setting(morning_checkin="on")
    seed(world)
    provider = answer(QUIET)
    assert (await fire(world, provider))[1] == "quiet"
    assert len(provider.calls) == 1 and not outbox()
    assert passes.overview()["recent"][0]["rationale"] == "Fine."


@pytest.mark.asyncio
@pytest.mark.parametrize("reply,error", [
    (invite("goal:unknown"), "unknown source"),
    (invite(), "needs a source"),
    (invite("GOAL", body="You missed the gym yesterday. Want to go?"), "do not claim"),
    (invite("GOAL"), "already done"),
    (dict(QUIET, action="later", at="2026-02-11T03:00:00-06:00"), "inside the window"),
])
async def test_unsupported_answers_are_rejected(reply, error):
    world = simulation.World("2026-02-12T08:00")
    simulation.habit_done(world)
    facts = await world.facts("morning")
    reply = json.loads(json.dumps(reply).replace("GOAL", facts["goals"][0]["ref"]))
    provider = answer(reply)
    with pytest.raises(ValueError, match=error):
        await passes.decide("morning", facts, world.now, world.now + 14400, may_wait=True, provider=provider)
    assert len(provider.calls) == 2 and error in provider.calls[1][2]


@pytest.mark.asyncio
async def test_focus_release_reassesses_before_sending(monkeypatch):
    world = simulation.World("2026-02-13T08:00")
    goal = world.goal("Gym", 4, done=(3,), source="gym")
    setting(morning_checkin="on")
    seed(world)
    key, _ = await fire(world, answer(invite("goal:" + goal, reason="goal_at_risk")))
    assert outbox() == [key]
    with automations.connection(transaction=True) as db:
        assert not passes.recheck(db, key, world.now + 60)
        assert passes.recheck(db, key, world.now + 3600)
    assert not outbox() and reminder(key)["handler"] == "pass:morning"
    # The workout was logged while Focus was on.
    from app import goals
    with automations.connection(transaction=True) as db:
        goals.record(db, dict(action="record", goals=[goal], day="2026-02-13"), world.now)
    world.now += 3600
    assert (await fire(world, answer(QUIET)))[1] == "quiet"
    assert not outbox() and reminder(key)["status"] == "completed"


@pytest.mark.asyncio
async def test_repeated_focus_holds_end():
    world = simulation.World("2026-02-13T08:00")
    simulation.conflict(world)
    setting(morning_checkin="on")
    seed(world)
    provider = answer(lambda p: invite(p["calendar"]["events"][0]["ref"]))
    for n in range(passes.MAX_DECISIONS):
        key, outcome = await fire(world, provider)
        assert outcome == "invite"
        world.now += 700
        with automations.connection(transaction=True) as db:
            assert passes.recheck(db, key, world.now)
    assert reminder(key)["status"] == "expired" and not outbox()


@pytest.mark.asyncio
async def test_full_saturday_moves_to_sunday_and_next_week_stays():
    world = simulation.World("2026-02-14T10:00")
    simulation.full_saturday(world)
    setting(weekly_checkin="on")
    seed(world)
    sunday = "2026-02-15T15:00:00-06:00"
    key, outcome = await fire(world, answer(dict(QUIET, action="later", reason="better_time", at=sunday)))
    assert outcome == "later" and not outbox()
    assert event_runs.claim(world.now + 3600) is None
    world.moment = datetime.fromisoformat(sunday).astimezone(world.zone)
    world.now = world.moment.timestamp()
    seed(world)
    assert (await fire(world, answer(invite(reason="weekly_review"))))[1] == "invite"
    assert outbox() == [key] and reminder(key)["follow_minutes"] == 180
    with automations.connection(transaction=True) as db:
        passes.expand(db, world.now + 86400)
    assert reminder("pass-weekly-2026-02-21")["due"] == datetime.fromisoformat("2026-02-21T10:00:00-06:00").timestamp()


@pytest.mark.asyncio
async def test_weekly_survives_an_unavailable_model():
    world = simulation.World("2026-02-14T10:00")
    setting(weekly_checkin="on", morning_checkin="on")
    seed(world)
    provider = answer(ValueError("offline"))
    outcomes = []
    for n in range(3):
        outcomes.append((await fire(world, provider, world.now + 1 + n * 400))[1])
    assert outcomes == ["retry", "retry", "invite"]
    assert reminder("pass-weekly-2026-02-14")["body"] == passes.STOCK


@pytest.mark.asyncio
async def test_morning_failure_stays_silent():
    world = simulation.World("2026-02-11T08:00")
    setting(morning_checkin="on")
    seed(world)
    for n in range(3):
        key, outcome = await fire(world, answer(ValueError("offline")), world.now + 1 + n * 400)
    assert outcome == "failed" and reminder(key)["status"] == "failed" and not outbox()


@pytest.mark.asyncio
async def test_explicit_moves_beat_the_schedule():
    world = simulation.World("2026-02-13T12:00")
    setting(weekly_checkin="on")
    with automations.connection(transaction=True) as db:
        passes.expand(db, world.now)
        key = "pass-weekly-2026-02-14"
        for handler, expected in (("reason", "pass:weekly"), ("notify", "notify")):
            schedule.modify(db, {"action": "move", "id": key, "at": "2026-02-15T15:00:00-06:00", "handler": handler},
                            world.phone.id, world.now)
            passes.expand(db, world.now + 60)
            assert db.execute("SELECT handler FROM event_details WHERE id=?", (key,)).fetchone()[0] == expected
    assert reminder(key)["due"] == datetime.fromisoformat("2026-02-15T15:00:00-06:00").timestamp()


def test_settings_reschedule_and_stop():
    world = simulation.World("2026-02-11T07:00")
    with automations.connection(transaction=True) as db:
        passes.expand(db, world.now)
    key = "pass-morning-2026-02-11"
    assert reminder(key)["due"] == world.now + 3600
    setting(morning_checkin_time="07:30")
    with automations.connection(transaction=True) as db:
        passes.expand(db, world.now)
        assert schedule.change_zone(db, "America/New_York", world.now, world.now)
        # 07:30 Eastern already passed. Moving the clock must not fire a surprise check.
        passes.expand(db, world.now)
    assert reminder(key)["status"] == "cancelled"
    assert reminder("pass-morning-2026-02-12")["due"] == datetime.fromisoformat("2026-02-12T07:30:00-05:00").timestamp()
    setting(morning_checkin="off")
    with automations.connection(transaction=True) as db:
        passes.expand(db, world.now)
    assert reminder("pass-morning-2026-02-12")["status"] == "cancelled"


@pytest.mark.asyncio
@pytest.mark.parametrize("report,outcome", [("leave", "waiting"), (None, "invite")])
async def test_evening_waits_for_home_only_when_known_away(report, outcome):
    world = simulation.World("2026-02-13T23:00")
    simulation.unclear_evening(world)
    setting(evening_checkin="on")
    if report:
        world.place(report)
    seed(world)
    provider = answer(lambda p: invite(p["goals"][0]["ref"]))
    key, result = await fire(world, provider)
    assert result == outcome
    if outcome == "waiting":
        assert not outbox() and event_runs.claim(world.now + 60) is None
        from app import signals
        home = world.now + 900
        with automations.connection(transaction=True) as db:
            signals.record(db, world.phone, "location", "arrival", home, home, transition="arrive", place="home")
            db.execute("""INSERT INTO place_reports(device,place,transition,observed,changed)
                VALUES(?,'home','arrive',?,1)""", (world.phone.id, home))
        world.now = home
        assert (await fire(world, provider))[1] == "invite"
    assert outbox() == [key]


@pytest.mark.asyncio
async def test_adaptive_debounces_and_respects_an_open_invitation():
    world = simulation.World("2026-02-11T11:00")
    simulation.class_day(world)
    setting(adaptive_checkin="on", morning_checkin="on")
    watch = passes.Watch()

    async def step(minutes=6):
        world.now += minutes * 60
        world.synced = datetime.fromtimestamp(world.now - 60, world.zone)
        return await watch.tick(world.now, world.sources)

    assert await step() is None
    world.event("Dentist", "13:30", "14:15")
    assert await step() is None
    key = await step()
    assert key == "pass-adaptive-2026-02-11-1"
    provider = answer(lambda p: invite(p["calendar"]["events"][0]["ref"], reason="changed_plan"))
    assert (await fire(world, provider))[1] == "invite"
    assert list(provider.calls[0][1]["new_flags"].values()) == ["Physics lab overlaps Dentist"]
    # The same conflict never asks twice, and a new one waits its turn.
    assert await step() is None and await step() is None
    world.event("Call", "13:45", "14:00")
    assert await step() is None and await step() is None
    with automations.connection(transaction=True) as db:
        db.execute("INSERT INTO invitations(id,device,state,expires,updated) VALUES('x',?,'pending',?,?)",
                   (world.phone.id, world.now + 90000, world.now))
    assert await step(passes.ADAPTIVE_GAP // 60) == "pass-adaptive-2026-02-11-2"
    provider = answer(lambda p: invite(p["calendar"]["events"][-1]["ref"], reason="changed_plan"))
    assert (await fire(world, provider))[1] == "quiet"


@pytest.mark.asyncio
async def test_followups_cap_and_completion(monkeypatch):
    world = simulation.World("2026-02-14T10:00")
    setting(weekly_checkin="on", checkin_followup_limit="1")
    seed(world)
    key, _ = await fire(world, answer(invite(reason="weekly_review")))
    with automations.connection(transaction=True) as db:
        invitations.submitted(db, key, world.phone.id, world.now + 5)
        child = db.execute("SELECT id FROM event_details WHERE interaction=?", (key,)).fetchone()[0]
        invitations.submitted(db, child, world.phone.id, world.now + 9000)
        assert db.execute("SELECT count(*) FROM event_details WHERE interaction=?", (key,)).fetchone()[0] == 1
        monkeypatch.setattr(invitations.time, "time", lambda: world.now + 9100)
        schedule.modify(db, {"action": "complete", "id": key}, world.phone.id, world.now + 9100)
    assert reminder(child)["status"] == "cancelled"
    context = invitations.conversation_context(dict(interaction=key, title="Weekly review", body="x", mode="conversation"))
    assert "A decision is open." in context


@pytest.mark.asyncio
async def test_tools_and_practice_store_nothing(monkeypatch):
    world = simulation.World("2026-02-11T08:00")
    simulation.conflict(world)
    ctx = tools.CallContext(world.phone, None, "r")
    out = await passes.practice({"kind": "morning"}, ctx, now=world.now, sources=world.sources,
                                provider=answer(lambda p: invite(p["calendar"]["events"][0]["ref"])))
    assert out["action"] == "invite" and out["practice"]
    assert not passes.overview()["recent"] and not outbox()
    monkeypatch.setattr(evidence, "Sources", world.sources)
    day = await dispatch.call("review_day", {"day": "2026-02-11"}, ctx)
    assert day["ok"] and "never infer attendance" in day["result"]["reading"] and "profile" not in day["result"]
    changed = await dispatch.call("update_setting", {"key": "morning_checkin", "value": "on", "reason": "x"}, ctx)
    assert changed["ok"] and passes.overview()["settings"]["morning_checkin"] == "on"
    assert set(passes.KEYS) <= set(registry.get("update_setting").parameters["properties"]["key"]["enum"])
