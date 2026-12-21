"""Durable status projection. Execution remains with the owning subsystem."""
import asyncio
from contextlib import closing, contextmanager
import json
import os
import time
import uuid

from . import migrations, store
from .contracts import JobSnapshot, Resource

FINAL = {"succeeded", "canceled", "failed"}
ACTIVE = ("queued", "running", "awaiting_input", "awaiting_approval", "retry_wait")
STATES = {
    "queued": {"running", "canceled", "failed", "outcome_unknown", "succeeded", "retry_wait"},
    "running": {"succeeded", "failed", "outcome_unknown", "retry_wait", "canceled", "awaiting_input"},
    "awaiting_input": {"queued", "canceled"},
    "awaiting_approval": {"running", "canceled"},
    "retry_wait": {"queued", "running", "canceled", "failed", "succeeded"},
    "outcome_unknown": {"succeeded", "failed", "running"},
}


@contextmanager
def transaction(write=True):
    with closing(store.connect("nova.db")) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def public(row):
    return JobSnapshot(**{k: row[k] for k in JobSnapshot.model_fields}).model_dump()


def publish(db, key):
    row = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
    data = public(row)
    db.execute("INSERT INTO job_events(job_id,device,scope,snapshot) VALUES(?,?,?,?)",
               (key, row["device"], row["scope"], json.dumps(data)))
    db.execute("DELETE FROM job_events WHERE seq <= (SELECT max(seq) FROM job_events)-4096")
    return data


def create(db, device, scope, kind, title, *, key=None, session=None, correlation=None,
           source=None, status="queued", resource=Resource.TOOL):
    now = time.time()
    key = key or uuid.uuid4().hex
    db.execute("""INSERT INTO jobs(id,device,scope,kind,title,status,created,updated,revision,
        session,correlation,source,resource,cancelable) VALUES(?,?,?,?,?,?,?,?,1,?,?,?,?,?)""",
        (key, device, scope, kind, title, status, now, now, session, correlation, source,
         resource, status == "awaiting_approval"))
    return publish(db, key)


def change(db, key, status, *, revision=None, reason=None):
    row = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
    if not row or revision is not None and row["revision"] != revision:
        return None
    if status not in STATES.get(row["status"], set()):
        return None
    db.execute("""UPDATE jobs SET status=?, updated=?, revision=revision+1, reason=?,
        attempt=attempt+?, cancelable=0, lease=NULL WHERE id=?""",
        (status, time.time(), reason, int(status == "running"), key))
    return publish(db, key)


def sync_approvals(db):
    if not migrations.active():
        return
    for row in db.execute("""SELECT j.id,a.status FROM jobs j JOIN approvals a ON a.id=j.id
            WHERE j.status='awaiting_approval' AND a.status IN ('expired','denied')""").fetchall():
        change(db, row["id"], "canceled", reason=row["status"])


def approved_job(db, row):
    from . import registry
    cap = registry.get(row["capability"])
    key = row["id"]
    source = row["args"].get("request_id") if cap.name == "approve_ops_request" else key
    create(db, row["device_id"], cap.scope, cap.name, cap.summary, key=key,
           session=row["session_id"], correlation=row["request_id"], source=source,
           status="awaiting_approval")
    db.execute("INSERT INTO interactions VALUES(?,?,?)", (key, key, row["expires_at"]))


def owns(device, key):
    if not migrations.active():
        return False
    with transaction(False) as db:
        r = db.execute("SELECT scope FROM jobs WHERE id=? AND device=?", (key, device.id)).fetchone()
        return bool(r and device.allows(r["scope"]))


def snapshot(device):
    with transaction(False) as db:
        cursor = db.execute("SELECT coalesce(max(seq),0) FROM job_events").fetchone()[0]
        rows = db.execute("""SELECT * FROM jobs WHERE device=? ORDER BY
            status IN ('succeeded','failed','canceled'), updated DESC""", (device.id,))
        items = []
        for row in rows:
            if device.allows(row["scope"]):
                if row["status"] in FINAL and len(items) >= 50:
                    break
                items.append(public(row))
        return {"cursor": cursor, "jobs": items}


def replay(device, cursor):
    with transaction(False) as db:
        first, last = db.execute("SELECT min(seq),max(seq) FROM job_events").fetchone()
        if cursor > (last or 0) or first and cursor < first-1:
            return None
        return [(r["seq"], json.loads(r["snapshot"])) for r in db.execute(
            "SELECT * FROM job_events WHERE seq>? AND device=? ORDER BY seq LIMIT 100",
            (cursor, device.id)) if device.allows(r["scope"])]


def begin_request(device, key, digest):
    with transaction() as db:
        r = db.execute("SELECT * FROM request_receipts WHERE device=? AND key=?", (device, key)).fetchone()
        if r:
            if r["digest"] != digest:
                return {"ok": False, "status": "conflict"}
            return json.loads(r["response"]) if r["response"] else {"ok": False, "status": "outcome_unknown"}
        db.execute("INSERT INTO request_receipts VALUES(?,?,?,NULL,?)", (device, key, digest, time.time()))


def finish_request(device, key, response):
    with transaction() as db:
        db.execute("UPDATE request_receipts SET response=? WHERE device=? AND key=? AND response IS NULL",
                   (json.dumps(response, default=str), device, key))


def memory_sync():
    with closing(store.connect("conversations.db")) as source:
        rows = source.execute("""SELECT id,device_id,memory_status FROM sessions
            WHERE ended_at IS NOT NULL ORDER BY ended_at DESC LIMIT 100""").fetchall()
    with transaction() as db:
        for r in rows:
            key = "memory-" + r["id"]
            state = {"pending": "queued", "running": "running", "done": "succeeded",
                     "failed": "failed"}.get(r["memory_status"])
            if not state:
                continue
            existing = db.execute("SELECT status FROM jobs WHERE id=?", (key,)).fetchone()
            if not existing:
                create(db, r["device_id"], "nova.memory", "memory", "Conversation memory",
                       key=key, session=r["id"], status=state, resource=Resource.REASONING)
            elif existing[0] != state and not (existing[0] == "retry_wait" and state == "queued"):
                if state == "queued" and existing[0] == "running":
                    state = "retry_wait"
                change(db, key, state)


async def reconcile():
    from . import worker_client, ops_client, approvals
    approvals.expire_stale()
    with transaction(False) as db:
        rows = db.execute("""SELECT * FROM jobs WHERE status IN ('running','outcome_unknown')
            AND kind != 'memory' ORDER BY coalesce(lease,0) LIMIT 20""").fetchall()
    for r in rows:
        if r["lease"] and r["lease"] > time.time():
            continue
        now = time.time()
        with transaction() as db:
            claimed = db.execute("""UPDATE jobs SET lease=? WHERE id=? AND revision=?
                AND (lease IS NULL OR lease<=?)""", (now+30, r["id"], r["revision"], now))
            if not claimed.rowcount:
                continue
        try:
            if r["kind"] == "approve_ops_request":
                result = await ops_client.get_request(r["source"])
            elif r["kind"] in ("propose_cursor_edit", "ask_worker"):
                result = await worker_client.get_job(r["source"])
            else:
                result = None
            state = {"done": "succeeded", "failed": "failed", "error": "failed",
                     "queued": "running", "running": "running"}.get((result or {}).get("status"), "outcome_unknown")
        except Exception:
            state = "outcome_unknown"
        with transaction() as db:
            change(db, r["id"], state, revision=r["revision"])


async def heartbeat(service):
    while True:
        try:
            with transaction() as db:
                db.execute("INSERT OR REPLACE INTO service_heartbeats VALUES(?,?,?,?)",
                           (service, os.getenv("NOVA_REVISION", "unknown"), int(os.getenv("NOVA_PROTOCOL","2")), time.time()))
            if service == "gateway":
                await reconcile()
            else:
                memory_sync()
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("Status refresh unavailable (%s)", type(exc).__name__)
        await asyncio.sleep(5)
