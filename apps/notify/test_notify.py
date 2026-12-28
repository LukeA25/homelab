import hashlib

from fastapi.testclient import TestClient
from app import db, main, push


def test_one_phone_and_separate_namespace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "notify.db")
    monkeypatch.setattr(main, "_TOKEN", "separate")
    monkeypatch.setenv("NOVA_PUSH_TOKEN", "fixture")
    monkeypatch.setattr(push, "_load", lambda: None)
    calls = []
    monkeypatch.setattr(push, "webpush", lambda **kw: calls.append(kw["subscription_info"]["endpoint"]))
    db.init_db()
    for endpoint in ["https://web.push.apple.com/old", "https://web.push.apple.com/current"]:
        db.upsert("nova", endpoint, "test", "test")
    body = {"app": "nova", "title": "Test", "url": "/gym/",
            "fingerprint": hashlib.sha256(endpoint.encode()).hexdigest()}
    client = TestClient(main.app)
    client.headers["Authorization"] = "Bearer separate"
    assert client.post("/api/send", json=body).status_code == 401
    client.headers["Authorization"] = "Bearer fixture"
    for path in ("//outside", "/gym/../finance/", "/__auth/"):
        assert client.post("/api/send", json=dict(body, url=path)).status_code == 400
    assert client.post("/api/send", json=body).json()["delivered"] == 1
    assert calls == [endpoint]
