from datetime import datetime, timezone
import time

import httpx
import pytest

from app import event_engine, guitar, gym, homework, monitoring, registry


@pytest.fixture
def routes(monkeypatch):
    calls = []
    responses = []

    def handle(request):
        calls.append(request)
        code, body = responses.pop(0)
        return httpx.Response(code, json=body)

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handle), **kw))
    return calls, responses


@pytest.mark.asyncio
async def test_homework_deadline_and_patch(routes):
    calls, responses = routes
    now = datetime(2026, 12, 21, 18, tzinfo=timezone.utc)
    rows = [{"done": False, "due": due} for due in (
        "2026-12-21T17:00", "2026-12-21T20:00", "2026-12-21T23:59", "2026-12-22T00:00")]
    responses.extend([(200, {"assignments": rows}), (200, {"done": True}), (204, None)])
    assert await event_engine.homework_count("2026-12-21", timezone.utc, now=now) == 2
    await homework.edit_assignment({"id": 1, "done": True}, None)
    assert calls[-1].method == "PATCH" and calls[-1].url.path == "/api/assignments/1"
    await homework.delete_assignment({"id": 1, "target": "entire series"}, None)
    assert calls[-1].url.path == "/api/assignments/1/series"
    assert registry.get("delete_homework").policy == "approval"


@pytest.mark.asyncio
async def test_activity_conflict_and_guitar_practice(routes):
    calls, responses = routes
    responses.extend([(200, []), (200, {"id": "5", "lastPracticed": "now", "lines": ["private"]})])
    assert not (await gym.journal({"revision": 1, "load": 150}, None))["ok"]
    result = await guitar.library("songs", "PATCH")({"id": 5, "touchPracticed": True}, None)
    assert calls[-1].url.path == "/api/songs/5"
    assert result == {"id": "5", "lastPracticed": "now"}


@pytest.mark.asyncio
async def test_telemetry_stale_and_missing_sensor(routes):
    calls, responses = routes
    for stamp in (time.time(), 1):
        responses.extend([(200, {"cpu_pct": 92, "updated_at": stamp, "cpu_history": [40, 92]}), (503, {})])
    stats = await monitoring.system_health({}, None)
    assert calls[0].url.path == "/api/system"
    assert stats["cpu_pct"] == 92 and stats["cpu_temperature_c"] is None
    with pytest.raises(ValueError):
        await monitoring.system_health({}, None)


@pytest.mark.asyncio
async def test_course_subject_and_collision(routes):
    calls, responses = routes
    courses = [{"code": "MATH 2810", "name": "Calculus"}]
    responses.extend([(200, {"courses": courses}), (201, {"id": 7})])
    result = await homework.create_assignment("Quiz", "my math class", "2030-01-01")
    assert result["id"] == 7 and b"MATH 2810" in calls[-1].content
    courses.append({"code": "MATH 2820", "name": "Analysis"})
    responses.append((200, {"courses": courses}))
    result = await homework.create_assignment("Quiz", "math", "2030-01-01")
    assert "2810" in result["question"] and "2820" in result["question"]
    assert calls[-1].method == "GET"


@pytest.mark.asyncio
async def test_another_set_uses_same_session_and_revision(routes, monkeypatch):
    import json
    calls, responses = routes
    events = [{"kind": "start", "session": "s"},
              {"kind": "set", "session": "s", "load": 65, "exercise": "press", "warm": False, "reps": 10}]
    args = dict(session="s", revision=2, reps=8, repeat_previous=True)
    responses.extend([(200, events), (200, {"revision": 3})])
    await gym.journal(args, None)
    event = json.loads(calls[-1].content)["event"]
    assert (event["load"],event["reps"],event["exercise"]) == (65,8,"press")
    responses.append((200, events + [{"kind": "undo", "session": "s"}]))
    assert not (await gym.journal(args, None))["ok"]
    assert calls[-1].method == "GET"
