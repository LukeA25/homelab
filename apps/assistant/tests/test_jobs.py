import asyncio
from concurrent.futures import ThreadPoolExecutor

from app import approvals, devices, dispatch, jobs, migrations, tools, worker_client


def test_jobs_concurrent_decisions_and_unknown(monkeypatch):
    migrations.apply()
    phone, _ = devices.enroll("phone", ["*"])
    other, _ = devices.enroll("other", ["*"])
    calls = []
    async def submit(key, prompt):
        calls.append(key)
        raise TimeoutError()
    monkeypatch.setattr(worker_client, "submit_change", submit)
    ctx = tools.CallContext(phone, "s", "r", action_id="one")
    def send(prompt):
        return asyncio.run(dispatch.call("propose_cursor_edit", {"prompt": prompt}, ctx))
    request = send("hello")
    assert send("hello") == request
    assert send("changed")["status"] == "conflict"
    key = request["approval_id"]
    before = jobs.snapshot(phone)
    assert before["jobs"][0]["status"] == "awaiting_approval"
    assert jobs.snapshot(other)["jobs"] == []
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: asyncio.run(dispatch.resolve_and_run(key, "yes", "ui", ctx)), range(2)))
    assert calls == [key]
    assert [e["status"] for _, e in jobs.replay(phone, before["cursor"])] == ["running", "outcome_unknown"]
    assert not jobs.replay(other, 0)
    async def lookup(key):
        return {"status": "done"}
    monkeypatch.setattr(worker_client, "get_job", lookup)
    asyncio.run(jobs.reconcile())
    assert jobs.snapshot(phone)["jobs"][0]["status"] == "succeeded"
    assert calls == [key]


def test_stale_cancellation_and_expiry():
    migrations.apply()
    with jobs.transaction() as db:
        job = jobs.create(db, "one", "worker.query", "test", "Test")
        assert jobs.change(db, job["id"], "running", revision=1)
        assert jobs.change(db, job["id"], "canceled", revision=1) is None
        assert jobs.change(db, job["id"], "succeeded")
        assert jobs.change(db, job["id"], "canceled") is None
    req = approvals.create(capability="propose_cursor_edit", args={}, read_back="Test",
                           device_id="one", session_id=None, request_id=None, ttl_seconds=-1)
    approvals.expire_stale()
    with jobs.transaction(False) as db:
        assert db.execute("SELECT status FROM jobs WHERE id=?", (req["id"],)).fetchone()[0] == "canceled"


def test_replay_after_scope_reduction():
    migrations.apply()
    device, _ = devices.enroll("limited", ["worker.query"])
    with jobs.transaction() as db:
        for _ in range(101):
            jobs.create(db, device.id, "nova.memory", "memory", "Private")
        jobs.create(db, device.id, "worker.query", "ask_worker", "Visible")
    assert [row["title"] for _, row in jobs.replay(device, 0)] == ["Visible"]


def test_timeout_does_not_mean_worker_completed(monkeypatch):
    migrations.apply()
    phone, _ = devices.enroll("phone", ["worker.query", "worker.status"])
    ctx = tools.CallContext(phone, "s", "r", action_id="ask")
    async def timeout(key, question):
        return {"id": key, "status": "timeout"}
    monkeypatch.setattr(worker_client, "ask_tracked", timeout)
    result = asyncio.run(dispatch.call("ask_worker", {"question": "test"}, ctx))
    assert not result["ok"] and result["status"] == "pending"
    assert jobs.snapshot(phone)["jobs"][0]["status"] == "running"
    assert jobs.owns(phone, result["job_id"])


def test_replay_eviction_preserves_audit_and_requests_reset():
    migrations.apply()
    device, _ = devices.enroll("test", ["worker.query"])
    with jobs.transaction() as db:
        job = jobs.create(db, device.id, "worker.query", "query", "Fixture")
        db.execute("UPDATE sqlite_sequence SET seq=4097 WHERE name='job_events'")
        jobs.change(db, job["id"], "running")
        assert [row[0] for row in db.execute("SELECT status FROM job_history ORDER BY revision")] == [
            "queued", "running"]
    assert jobs.replay(device, 1) is None
    assert jobs.snapshot(device)["jobs"][0]["status"] == "running"
