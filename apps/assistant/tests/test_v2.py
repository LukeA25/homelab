import asyncio
from types import SimpleNamespace
from fastapi.testclient import TestClient
from app import approvals, devices, jobs, main, migrations, v2


def test_scoped_snapshot_cancel_and_replay():
    migrations.apply()
    phone, token = devices.enroll("one", ["*"])
    _, other = devices.enroll("two", ["*"])
    headers = {"X-Assistant-Token": token}
    with TestClient(main.app) as client:
        assert client.get("/api/v2/jobs").status_code == 401
        assert client.get("/api/v2/readiness", headers=headers).json()["ready"] is False
        assert len(client.get("/api/v2/capabilities", headers=headers).json()["capabilities"]) == 36
        first = client.get("/api/v2/jobs", headers=headers).json()
        item = approvals.create(capability="propose_cursor_edit", args={"prompt": "test"},
            read_back="test", device_id=phone.id, session_id="s", request_id="r", ttl_seconds=600)
        path = "/api/v2/jobs/" + item["id"]
        assert client.get(path, headers={"X-Assistant-Token": other}).status_code == 404
        assert client.get(path, headers=headers).json()["cancelable"]
        assert client.get("/api/v2/interactions", headers=headers).json()["interactions"][0]["id"] == item["id"]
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
