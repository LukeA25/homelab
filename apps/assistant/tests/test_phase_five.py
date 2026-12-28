from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app import agenda, automations, devices, dispatch, migrations, tools


@pytest.fixture
def owner():
    migrations.apply()
    return devices.enroll(
        "phone",
        ["planning.read", "planning.write", "app.home", "nova.automations", "gym.read"],
    )[0]


async def change(device, action, **fields):
    ctx = tools.CallContext(device, "thread", uuid4().hex, action_id=uuid4().hex)
    result = await dispatch.call("change_plan", dict(action=action, **fields), ctx)
    assert result["ok"], result
    return result["result"]


@pytest.mark.asyncio
async def test_effective_goal_and_pause(owner):
    goal = await change(
        owner,
        "goal",
        metric="frequency",
        source="gym",
        title="Gym",
        target=4,
        cadence="week",
        day="2025-01-06",
    )
    visit = await change(owner, "record", goals=[goal["id"]], day="2025-01-07")
    assert (await change(owner, "record", goals=[goal["id"]], day="2025-01-07"))[
        "id"
    ] == visit["id"]
    await change(
        owner,
        "pause",
        id=goal["id"],
        revision=1,
        day="2025-01-09",
        through="2025-01-10",
    )
    await change(owner, "target", id=goal["id"], revision=2, day="2099-01-05", target=3)
    ctx = tools.CallContext(owner, None, None)
    old = (await agenda.inspect({"day": "2025-01-08"}, ctx))["goals"][0]
    assert (old["confirmed"], old["target"], old["state"]) == (1, 4, "excused")
    assert (await agenda.inspect({"day": "2099-01-05"}, ctx))["goals"][0]["target"] == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("metric", ["boolean", "quantity", "duration", "milestone"])
async def test_correction_counts_once(owner, metric):
    goal = await change(
        owner,
        "goal",
        metric=metric,
        cadence="day",
        title="Test",
        unit="pages",
        target=1,
    )
    activity = await change(
        owner, "record", goals=[goal["id"]], amount=1, confidence="tentative"
    )
    ctx = tools.CallContext(owner, None, None)
    assert (await agenda.inspect({}, ctx))["goals"][0]["tentative"] == 1
    await change(
        owner, "correct", id=activity["id"], revision=1, confidence="confirmed"
    )
    assert (await agenda.inspect({}, ctx))["goals"][0]["state"] == "met"


@pytest.mark.asyncio
async def test_task_completion_and_replay(owner):
    due = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    task = await change(owner, "task", title="Test", minutes=25, remind_at=due)
    ctx = tools.CallContext(owner, None, "key", action_id="unique")
    args = {"action": "complete", "id": task["id"], "revision": 1}
    first = await agenda.change(args, ctx)
    assert first["status"] == "done" and await agenda.change(args, ctx) == first
    with automations.connection() as db:
        assert (
            db.execute("SELECT status FROM personal_reminders").fetchone()[0]
            == "cancelled"
        )
    assert not (await agenda.change(dict(args, action="reopen"), ctx))["ok"]


def test_import_after_verbal_and_correction(owner):
    from app import goals, gym

    with automations.connection(transaction=True) as db:
        goal = goals.change(
            db,
            {
                "action": "goal",
                "title": "Gym",
                "source": "gym",
                "metric": "frequency",
                "cadence": "week",
                "target": 4,
            },
            owner,
            1800000000,
        )
        goals.record(db, {"action": "record", "goals": [goal["id"]]}, 1800000000)
        session = {"id": "abc", "eligible": True, "at": 1800000000000}
        for _ in range(2):
            gym.import_visits(db, [session], goal, 1800000000)
        assert db.execute("SELECT count(*) FROM activities").fetchone()[0] == 1
        gym.import_visits(db, [dict(session, eligible=False)], goal, 1800000000)
        assert db.execute("SELECT withdrawn FROM activities").fetchone()[0] == 1


def test_calendar_projection_and_wake(owner):
    from app import availability, wake

    data = {
        "start": "2026-06-01T00:00:00Z",
        "end": "2026-06-07T00:00:00Z",
        "updated_at": "2026-06-01T01:00:00Z",
        "events": [
            {
                "id": "abc",
                "calendar_id": "test",
                "uid": "one",
                "instance": "",
                "title": "Class",
                "start": "2026-06-02T12:00:00Z",
                "end": "2026-06-02T13:00:00Z",
            }
        ],
    }
    availability.reconcile(data)
    availability.reconcile(data)
    with automations.connection(transaction=True) as db:
        assert db.execute("SELECT revision FROM commitments").fetchone()[0] == 1
        now = datetime.fromisoformat("2026-06-01T08:45:00-05:00")
        assert not wake.claim(db, now - timedelta(minutes=1))
        assert wake.claim(db, now)
        assert not wake.claim(db, now)
    assert availability.windows(0, 7200, [(1800, 3600)], 30, 5, 10) == [(4500, 6600)]


def test_calendar_exception_is_conditional():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app import calendar_changes, calendar_service
    from icalendar import Calendar

    cal = SimpleNamespace(url="https://caldav.icloud.com/test/")
    raw = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:class
SUMMARY:Class
DTSTART:20260601T130000Z
DTEND:20260601T140000Z
RRULE:FREQ=WEEKLY;COUNT=4
END:VEVENT
END:VCALENDAR
"""
    cal.search = lambda **kw: [
        SimpleNamespace(
            url=cal.url + "event.ics", get_icalendar_component=lambda: {"UID": "class"}
        )
    ]
    client = MagicMock()
    current = SimpleNamespace(status=200, headers={"ETag": '"v1"'}, raw=raw)
    client.request.side_effect = [current, SimpleNamespace(status=204), current]
    args = {
        "uid": "class",
        "title": "Class",
        "etag": '"v1"',
        "start": "2026-06-08T13:00:00+00:00",
        "end": "2026-06-08T14:00:00+00:00",
        "instance": "2026-06-08T13:00:00+00:00",
    }
    assert (
        calendar_changes.change(
            client, cal, args, "cancel", calendar_service.event_bounds
        )["status"]
        == "cancelled"
    )
    sent = client.request.call_args.kwargs
    assert sent["method"] == "PUT" and sent["headers"]["If-Match"] == '"v1"'
    master, exception = Calendar.from_ical(sent["body"]).walk("VEVENT")
    assert "RRULE" in master and str(exception["STATUS"]) == "CANCELLED"
    args["etag"] = '"old"'
    assert (
        calendar_changes.change(
            client, cal, args, "cancel", calendar_service.event_bounds
        )["status"]
        == "conflict"
    )
    assert client.request.call_count == 3


@pytest.mark.asyncio
async def test_import_explicit_goal_once(owner, monkeypatch):
    from app import gym, phase5_setup

    async def attendance(resource):
        assert resource == "attendance"
        return {
            "sessions": [],
            "targets": [{"id": "weekly", "target": 4, "at": 1800000000000}],
        }

    monkeypatch.setattr(gym, "_read", attendance)
    with automations.connection(transaction=True) as db:
        db.execute("INSERT INTO push_primary VALUES(1,?,'fixture')", (owner.id,))
    await phase5_setup.import_gym()
    await phase5_setup.import_gym()
    with automations.connection() as db:
        assert [r[0] for r in db.execute("SELECT target FROM goal_versions")] == [4]


@pytest.mark.asyncio
async def test_explicit_link_for_cancelled_occurrence(owner):
    from app import availability, nova_config, wake

    device = devices.enroll(
        "wake-device", ["home.tv", "home.lights", "home.scenes", "calendar.read"]
    )[0]
    now = datetime.now(nova_config.zone())
    start = (now + timedelta(days=2)).replace(hour=10, minute=0)
    snapshot = {
        "start": now.isoformat(),
        "end": (start + timedelta(days=2)).isoformat(),
        "updated_at": now.isoformat(),
        "events": [
            {
                "id": "class",
                "calendar_id": "test",
                "uid": "one",
                "instance": "a",
                "title": "Class",
                "start": start.isoformat(),
                "end": (start + timedelta(hours=1)).isoformat(),
            }
        ],
    }
    availability.reconcile(snapshot)
    args = {
        "id": "class",
        "revision": 1,
        "day": str(start.date()),
        "title": "Class",
        "time": "09:15",
        "action": "link",
    }
    assert (await wake.link(args, tools.CallContext(device, None, "request")))["status"]=="linked"
    availability.reconcile(
        dict(snapshot, events=[], updated_at=(now + timedelta(seconds=1)).isoformat())
    )
    with automations.connection() as db:
        assert db.execute("SELECT status FROM commitments").fetchone()[0] == "missing"
        assert db.execute("SELECT count(*) FROM wake_overrides").fetchone()[0] == 0
    availability.confirmed_cancel("test", "one", "a", False)
    with automations.connection() as db:
        assert wake.inspect(db, start.date())["time"] == "09:15"
        assert db.execute("SELECT count(*) FROM wake_overrides").fetchone()[0] == 1


def test_calendar_direct_grants_are_pinned(owner):
    from types import SimpleNamespace

    from app import calendar_changes

    cal = SimpleNamespace(name="Test", url="https://caldav.icloud.com/test/")
    calendar_changes.select_calendars([cal], ["Test"])
    assert calendar_changes.selected(cal)
    assert not calendar_changes.selected(
        SimpleNamespace(name="Test", url="https://caldav.icloud.com/different/")
    )
def test_plan_http_concurrency_and_scopes():
    from app import main
    from fastapi.testclient import TestClient

    migrations.apply()
    _, token = devices.enroll(
        "planning-owner", ["app.home", "planning.read", "planning.write"]
    )
    _, other = devices.enroll("restricted", ["app.home"])
    with TestClient(main.app) as client:
        path = "/api/v2/plan"
        headers = {
            "Authorization": "Bearer " + token,
            "Idempotency-Key": "task-creation-fixture",
        }
        assert (
            client.get(path, headers={"Authorization": "Bearer " + other}).status_code
            == 403
        )
        body = {"action": "task", "title": "Choose reading", "minutes": 20}
        first = client.post(path + "/change_plan", json=body, headers=headers)
        assert first.status_code == 200
        assert (
            client.post(path + "/change_plan", json=body, headers=headers).json()
            == first.json()
        )
        assert (
            client.post(
                path + "/change_plan", json=dict(body, minutes=10), headers=headers
            ).status_code
            == 409
        )
        assert len(client.get(path, headers=headers).json()["tasks"]) == 1
        headers["Idempotency-Key"] = "task-edit-fixture"
        edit = {
            "action": "edit",
            "id": first.json()["result"]["id"],
            "revision": 2,
            "title": "Stale",
        }
        assert (
            client.post(path + "/change_plan", json=edit, headers=headers).status_code
            == 409
        )


def test_uncertain_calendar_write_is_not_replayed(owner):
    from types import SimpleNamespace

    from app import calendar_changes

    calendar = SimpleNamespace(url="https://example.icloud.com/test/")

    def lost_response():
        raise TimeoutError

    with pytest.raises(TimeoutError):
        calendar_changes.submit(calendar, "one", "PUT", '"v1"', lost_response)
    assert (
        calendar_changes.submit(calendar, "one", "PUT", '"v1"', lost_response).status
        == 409
    )
    with automations.connection() as db:
        assert (
            db.execute("SELECT state FROM calendar_operations").fetchone()[0]
            == "pending"
        )


@pytest.mark.asyncio
async def test_calendar_categories_and_clarification(owner, monkeypatch):
    from app import bootstrap, calendar_categories, calendar_service, sessions, store

    store.atomic_write(
        store.path("calendar/direct.json"),
        '{"a":"Spiritual","b":"School","c":"Personal","d":"Work","e":"BYX Brotherhood"}',
    )
    phone = devices.enroll(
        "calendar-phone", ["calendar.write", "calendar.read", "nova.memory"]
    )[0]
    calls = []

    async def send(operation, args):
        assert operation == "batch"
        calls.append(args)
        return {"status": "created"}

    monkeypatch.setattr(calendar_service, "_call", send)
    sid = sessions.create("text", phone.id)
    key = "th_" + sid

    async def add(
        title, text, calendar=None, thread=key, device=phone, start="2026-12-23"
    ):
        args = dict(operation="create", title=title, start=start, end="2026-12-24")
        if calendar:
            args["calendar"] = calendar
        if device == phone and thread == key:
            sessions.add_turn(sid, "user", text)
        ctx = tools.CallContext(device, thread, uuid4().hex, text)
        return (await dispatch.call("calendar_direct", args, ctx))["result"]["status"]

    for title in ("Holy Hour", "Spiritual direction"):
        assert await add(title, "Add " + title + " tomorrow") == "created"
        assert calls[-1]["calendar"] == "Spiritual"
    assert not calendar_categories.examples(phone)
    assert await add("Meeting", "Add a meeting tomorrow")=="created"
    assert calls[-1]["calendar"] == "Personal"
    other=devices.enroll("calendar-other",["calendar.write","calendar.read"])[0]
    assert (
        await add("Study circle", "Add study circle to Work tomorrow", "Personal")
        == "created"
    )
    assert calls[-1]["calendar"] == "Work"
    assert (
        await add("Study circle", "Schedule study circle tomorrow", thread="next")
        == "created"
    )
    assert calls[-1]["calendar"] == "Work"
    for prompt in (
        bootstrap.live_voice_instructions(phone),
        bootstrap.classic_instructions(phone),
    ):
        assert "Calendar category for Study circle: Work" in prompt
    assert await add("Holy Hour", "Add holy hour to Personal tomorrow") == "created"
    assert calls[-1]["calendar"] == "Personal"
    assert not calendar_categories.examples(other)


def test_evening_agenda_in_initial_prompts(owner, monkeypatch):
    from zoneinfo import ZoneInfo
    from app import bootstrap, calendar_events

    phone = devices.enroll("agenda", ["calendar.read", "calendar.write"])[0]
    now = datetime(2026, 12, 23, 15, tzinfo=ZoneInfo("America/New_York"))
    monkeypatch.setattr(bootstrap, "local_now", lambda: now)
    data = {
        "updated_at": now.isoformat(),
        "start": "2026-12-23T00:00:00-06:00",
        "end": "2026-12-30T00:00:00-06:00",
        "events": [
            {"title": title, "start": f"2026-12-23T{hour}:00:00-06:00",
             "end": f"2026-12-23T{hour+2}:00:00-06:00", "all_day": False,
             "location": "private address", "uid": "provider-id"}
            for title, hour in [("Earlier", 10), ("Direction", 16), ("Evening call", 19)]
        ],
    }
    monkeypatch.setattr(calendar_events, "snapshot", lambda: data)
    for prompt in (bootstrap.live_voice_instructions, bootstrap.live_backend_instructions,
                   bootstrap.classic_instructions):
        text = prompt(phone)
        assert "17:00 to 12-23 19:00" in text and "Direction" in text
        assert "20:00 to 12-23 22:00" in text and "Evening call" in text
        assert all(value not in text for value in ("Earlier", "private address", "provider-id"))
    assert "Evening call" not in bootstrap.briefing(owner)
    data["updated_at"] = (now - timedelta(minutes=20)).isoformat()
    assert "Upcoming agenda" not in bootstrap.briefing(phone)
    data["updated_at"] = "invalid"
    assert "Upcoming agenda" not in bootstrap.briefing(phone)
