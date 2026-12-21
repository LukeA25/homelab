import asyncio
from types import SimpleNamespace
from fastapi.testclient import TestClient
from app import approvals, devices, jobs, main, migrations, v2, registry


def test_scoped_snapshot_cancel_and_replay():
    migrations.apply()
    phone, token = devices.enroll("one", ["*"])
    _, other = devices.enroll("two", ["*"])
    headers = {"X-Assistant-Token": token}
    with TestClient(main.app) as client:
        assert client.get("/api/v2/jobs").status_code == 401
        assert client.get("/api/v2/readiness", headers=headers).json()["ready"] is False
        assert {c["name"] for c in client.get("/api/v2/capabilities", headers=headers).json()["capabilities"]} == set(registry.load())
        first = client.get("/api/v2/jobs", headers=headers).json()
        item = approvals.create(capability="propose_cursor_edit", args={"prompt": "test"},
            read_back="test", device_id=phone.id, session_id="s", request_id="r", ttl_seconds=600)
        path = "/api/v2/jobs/" + item["id"]
        assert client.get(path, headers={"X-Assistant-Token": other}).status_code == 404
        assert client.get(path, headers=headers).json()["cancelable"]
        assert client.get("/api/v2/interactions", headers=headers).json()["interactions"][0]["id"] == item["id"]
        card = "/api/v2/interactions/" + item["id"]
        assert client.get(card, headers=headers).json()["summary"] == "test"
        assert client.get(card, headers={"X-Assistant-Token": other}).status_code == 404
        assert client.post(path + "/cancel", headers=headers, json={"revision": 1}).status_code == 422
        headers["Idempotency-Key"] = "unique"
        for _ in range(2):
            assert client.post(path + "/cancel", headers=headers, json={"revision": 1}).json()["status"] == "success"
        assert client.post(path + "/cancel", headers=headers, json={"revision": 2}).status_code == 409
        assert client.get(path, headers=headers).json()["status"] == "canceled"
        assert client.post("https://nova.home.arpa" + path + "/cancel", headers=headers,
                           json={"revision": 1}).status_code == 403

        async def check_stream():
            async def connected():
                return False
            req = SimpleNamespace(is_disconnected=connected, url=SimpleNamespace(hostname="test"))
            stream = v2.stream(req, phone, first["cursor"])
            assert "alive" in await anext(stream)
            assert "awaiting_approval" in await anext(stream)
            assert "canceled" in await anext(stream)
            await stream.aclose()
            devices.revoke("one")
            assert await anext(v2.stream(req, phone, 0), None) is None

        asyncio.run(check_stream())
        assert jobs.replay(phone, 999) is None


def test_readiness_hold_and_version_gates(monkeypatch):
    from app import engine
    migrations.apply()
    monkeypatch.setenv("NOVA_ENGINE_HOLD", "1")
    monkeypatch.setenv("NOVA_REVISION", "abc123")
    async def held(name):
        assert name == "engine-held"
        jobs.beat(name)
    monkeypatch.setattr(jobs, "heartbeat", held)
    asyncio.run(engine.main())
    assert v2.readiness()["held"] and v2.readiness()["compatible"] and not v2.readiness()["ready"]
    import pytest
    with pytest.raises(RuntimeError):
        jobs.require_gateway_pair()
    jobs.beat("gateway")
    jobs.require_gateway_pair()
    jobs.beat("engine")
    assert v2.readiness()["ready"]
    monkeypatch.setenv("NOVA_REVISION", "different")
    with pytest.raises(RuntimeError):
        jobs.require_gateway_pair()
    assert not v2.readiness()["ready"]
    jobs.beat("engine")
    with jobs.transaction() as db:
        db.execute("UPDATE service_heartbeats SET updated=0")
    assert not v2.readiness()["ready"]


def test_direct_home_key_and_scoped_signals(monkeypatch):
    from app import ha, store
    from datetime import datetime, timezone
    migrations.apply()
    _, token = devices.enroll("phone", ["home.lights", "events.location"])
    calls = []
    async def lights(room, body):
        calls.append(room)
        return {"ok": True}
    monkeypatch.setattr(ha, "set_room", lights)
    headers = {"X-Assistant-Token": token, "Idempotency-Key": "light"}
    with TestClient(main.app) as client:
        for _ in range(2):
            assert client.post("/api/rooms/bedroom", headers=headers, json={"on": True}).json()["ok"]
        assert calls == ["bedroom"]
        assert client.post("/api/rooms/bedroom", headers=headers, json={"on": False}).status_code == 409
        assert client.post("/api/scenes/day", headers=headers).status_code == 403
        body = {"place": "home", "observed_at": datetime.now(timezone.utc).isoformat(), "transition": "arrive"}
        for _ in range(2):
            assert client.post("/api/events/location", headers=headers, json=body).status_code == 200
        with store.connect("events.db") as db:
            assert db.execute("SELECT count(*) FROM event_signals").fetchone()[0] == 1
        res = client.post("/api/v2/jobs/missing/cancel", headers=headers, json={"revision": "private-data"})
        assert res.status_code == 422 and "private-data" not in res.text
        assert res.json()["request_id"] == res.headers["X-Request-Id"]
