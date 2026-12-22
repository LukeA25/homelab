from contextlib import closing
from datetime import datetime, timezone
import json
import hmac
import time

from fastapi.testclient import TestClient
import pytest

from app import devices, memory_seed, notifications, observations, store
from app.main import app


def enrollment(device, token):
    expires = int(time.time()) + 120
    fingerprint = "a" * 64
    message = f"primary:{device.id}:{fingerprint}:{expires}"
    proof = hmac.new(token.encode(), message.encode(), "sha256").hexdigest()
    return notifications.Enrollment(fingerprint=fingerprint, expires=expires, proof=proof)


@pytest.mark.asyncio
async def test_queue_waits_for_fresh_off_and_rechecks(monkeypatch):
    now = time.time()
    with closing(store.connect("events.db")) as db:
        for key in ("a", "b"):
            notifications.record_homework(db, {"id": key, "local_day": "today", "expires": now + 3600}, 1, now)
    calls = []

    async def completed(day, zone):
        calls.append(day)
        return 0

    monkeypatch.setenv("NOVA_PUSH_TOKEN", "test")
    await notifications.release(completed, timezone.utc)
    assert calls == []
    client = TestClient(app)
    _, token = devices.enroll("phone", ["notifications.dnd", "notifications.read", "events.location"])
    auth = {"Authorization": f"Bearer {token}"}
    stamp = datetime.now(timezone.utc).isoformat()
    assert client.put("/api/dnd", json={"enabled": False, "observed_at": stamp}, headers=auth).json()["state"] == "off"
    await notifications.release(completed, timezone.utc)
    assert calls == ["today"]
    assert {r["status"] for r in client.get("/api/notifications", headers=auth).json()} == {"cancelled", "superseded"}
    place = {"place": "gym", "transition": "arrive", "observed_at": stamp}
    assert client.post("/api/events/location", headers=auth, json=place).json()["status"] == "recorded"
    assert client.post("/api/events/location", headers=auth, json=place).json()["status"] == "ignored"


def test_seed_requires_reviewed_user_excerpt_and_deduplicates():
    export = [{"id": "c", "mapping": {"n": {"message": {"author": {"role": "user"}, "id": "m",
               "content": {"parts": ["I play guitar."]}}}}}]
    review = [{"conversation_id": "c", "message_id": "m", "excerpt": "I play guitar."}]
    assert memory_seed.apply(export, review) == 1
    assert memory_seed.apply(export, review) == 0
    assert observations.recent()[0]["source"]["message_id"] == "m"
    with pytest.raises(ValueError):
        memory_seed.apply(export, [{**review[0], "excerpt": "I play violin."}])


@pytest.mark.asyncio
@pytest.mark.parametrize(("destination", "path"), [(None, "/homework/"), ("homework", "/homework/")])
async def test_push_handoff_once(monkeypatch, destination, path):
    import httpx

    now = time.time()
    with closing(store.connect("events.db")) as db:
        notifications.record_homework(db, {"id": "abc", "local_day": "today", "expires": now + 60}, 1, now)
        db.execute("INSERT INTO focus VALUES (1,0,?)", (now,))
    device, _ = devices.enroll("phone", ["app.home", "app.homework"])
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "test")
    notifications.select_primary(enrollment(device, "test"), device)
    calls = []

    def handoff(request):
        calls.append(request)
        return httpx.Response(200, json={"delivered": 1, "failed": 0, "removed": 0})

    client_type = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client_type(transport=httpx.MockTransport(handoff), **kw))
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "test")
    if destination is None:
        monkeypatch.delenv("NOVA_HOMEWORK_PUSH_APP", raising=False)
    else:
        monkeypatch.setenv("NOVA_HOMEWORK_PUSH_APP", destination)

    async def incomplete(day, zone):
        return 1

    await notifications.release(incomplete, timezone.utc)
    await notifications.release(incomplete, timezone.utc)
    assert len(calls) == 1 and calls[0].url.path == "/api/send"
    payload = json.loads(calls[0].content)
    assert (payload["app"], payload["url"]) == ("nova", path)
    with closing(store.connect("events.db")) as db:
        assert db.execute("SELECT status,accepted FROM notifications").fetchone()[:] == ("submitted", 1)


@pytest.mark.asyncio
async def test_gym_duplicate_focus_and_revocation(monkeypatch):
    from datetime import timedelta
    from app import nova_config
    import httpx

    monkeypatch.setenv("GYM_OUTBOX_TOKEN", "fixture")
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "fixture2")
    phone, _ = devices.enroll("phone", ["app.home", "app.gym"])
    other, _ = devices.enroll("other", ["app.home"])
    selection = enrollment(phone, "fixture2")
    with pytest.raises(notifications.HTTPException):
        notifications.select_primary(selection, other)
    notifications.select_primary(selection, phone)
    notifications.clear_primary(selection, other)
    today = datetime.now(nova_config.zone()).date()
    review = notifications.GymReview(period=today - timedelta(days=(today.weekday() + 1) % 7))
    for _ in range(2):
        notifications.submit_review(review, "Bearer fixture")
    now = time.time()
    assert notifications.settings_view(other)["primary"] is None
    assert notifications.settings_view(phone)["queued"] == 1
    with closing(store.connect("events.db")) as db:
        notifications.record_homework(db, {"local_day": today.isoformat()}, 0, now)
        db.execute("INSERT INTO focus VALUES(1,1,?)", (now,))
    calls = []

    async def send(self, url, **kw):
        calls.append(kw["json"])
        return httpx.Response(200, request=httpx.Request("POST", url), json={"delivered": 1, "failed": 0})

    monkeypatch.setattr(httpx.AsyncClient, "post", send)
    await notifications.release(None, timezone.utc)
    devices.revoke(phone.id)
    with closing(store.connect("events.db")) as db:
        db.execute("UPDATE focus SET enabled=0")
    await notifications.release(None, timezone.utc)
    assert calls == []
    new, _ = devices.enroll("new", ["app.home", "app.gym"])
    notifications.select_primary(enrollment(new, "fixture2"), new)
    for _ in range(2):
        await notifications.release(None, timezone.utc)
    assert [c["url"] for c in calls] == ["/gym/"]


@pytest.mark.asyncio
@pytest.mark.parametrize("code,counts,status", [
    (403, {}, "failed"),
    (200, {"delivered": 0, "failed": 0, "unknown": 1}, "unknown"),
    (200, {"delivered": 0, "failed": 0}, "no_subscribers"),
    (200, {"delivered": 1, "failed": 0}, "submitted"),
])
async def test_concurrent_release_claims_only_once(monkeypatch, code, counts, status):
    import asyncio
    import httpx
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "fixture")
    phone, _ = devices.enroll("phone", ["app.home", "app.homework"])
    notifications.select_primary(enrollment(phone, "fixture"), phone)
    now = time.time()
    with closing(store.connect("events.db")) as db:
        notifications.record_homework(db, {"id": "test", "local_day": "today", "expires": now + 60}, 1, now)
        db.execute("INSERT INTO focus VALUES(1,0,?)", (now,))
    calls = []

    async def send(self, url, **kw):
        calls.append(kw["json"])
        await asyncio.sleep(0)
        return httpx.Response(code, request=httpx.Request("POST", url), json=counts)

    async def incomplete(day, zone):
        await asyncio.sleep(0)
        return 1

    monkeypatch.setattr(httpx.AsyncClient, "post", send)
    await asyncio.gather(*(notifications.release(incomplete, timezone.utc) for _ in range(2)))
    assert len(calls) == 1
    with closing(store.connect("events.db")) as db:
        assert db.execute("SELECT status FROM notifications WHERE event='test'").fetchone()[0] == status


@pytest.mark.asyncio
async def test_checkin_is_intent_only_and_owned(monkeypatch):
    import httpx
    from datetime import timedelta
    from app import automations, migrations
    migrations.apply()
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "fixture")
    phone, _ = devices.enroll("phone", ["app.home"])
    other, _ = devices.enroll("other", ["app.home"])
    notifications.select_primary(enrollment(phone, "fixture"), phone)
    with automations.connection(transaction=True) as db:
        db.execute("INSERT INTO focus VALUES(1,0,?)", (time.time(),))
        automations.insert(db, "voice-q", None, datetime.now(timezone.utc) - timedelta(seconds=2),
                           "Plan", "Still going?", "question")
    automations.queue_due()
    calls = []

    async def send(self, url, **kw):
        calls.append(kw["json"])
        return httpx.Response(200, request=httpx.Request("POST", url), json={"delivered": 1, "failed": 0})

    monkeypatch.setattr(httpx.AsyncClient, "post", send)
    await notifications.release(None, timezone.utc)
    key = calls[0]["url"].split("checkin=")[1]
    assert notifications.card(key, phone)["body"] == "Still going?"
    with pytest.raises(notifications.HTTPException):
        notifications.card(key, other)
    for answer in ["no", "yes"]:
        assert notifications.respond(key, notifications.Intent(decision=answer), phone)["decision"] == "no"
    await notifications.release(None, timezone.utc)
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_app_samples_use_focus_and_open_each_app(monkeypatch):
    from datetime import timezone
    import httpx

    phone, _ = devices.enroll("phone", ["app.home", "app.homework", "app.gym"])
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "fixture")
    notifications.select_primary(enrollment(phone, "fixture"), phone)
    notifications.queue_app_samples()
    with closing(store.connect("events.db")) as db:
        db.execute("INSERT INTO focus VALUES(1,1,?)", (time.time(),))
    paths = []

    async def send(self, url, **kwargs):
        paths.append(kwargs["json"]["url"])
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"delivered": 1, "failed": 0})

    monkeypatch.setattr(httpx.AsyncClient, "post", send)
    await notifications.release(None, timezone.utc)
    assert paths == []
    with closing(store.connect("events.db")) as db:
        db.execute("UPDATE focus SET enabled=0")
    for _ in range(3):
        await notifications.release(None, timezone.utc)
    assert sorted(paths) == ["/gym/", "/homework/"]
