"""Gateway-owned operations. Sessions subscribe to results, never own execution."""

import asyncio
import json
import logging
import re
import time
from uuid import uuid4

from . import audit, devices, jobs, reqctx

log = logging.getLogger("nova.voice_work")
SELECT = """SELECT w.*, j.device,j.session,j.status,j.revision,j.cancelable,j.created,j.lease
            FROM voice_work w JOIN jobs j ON j.id=w.id """
LEASE = 150
MAX_AGE = 300
CONTROLS = {"control_voice_work", "close_session"}
_wake = None


def label(tool):
    return tool.removeprefix("change_").removesuffix("_direct").replace("_", " ")


def with_completed(message, done):
    """Lead with confirmed steps when a request stops before finishing."""
    return f"Already done: {'; '.join(done)}. Remaining: {message}" if done else message


def confirmed_steps(db, key):
    from . import registry

    rows = db.execute(
        "SELECT tool FROM voice_steps WHERE job=? AND state='done' ORDER BY ordinal",
        (key,),
    ).fetchall()
    return [
        label(r["tool"])
        for r in rows
        if r["tool"] not in CONTROLS
        and (cap := registry.get(r["tool"]))
        and cap.effect == "write"
    ]


def allowed(row, device):
    return bool(
        device
        and device.id == row["device"]
        and device.allows("nova.voice")
        and list(device.scopes) == json.loads(row["scopes"])
    )


def enqueue(db, device, thread, call, delegation, span, instruction):
    existing = db.execute(
        "SELECT id FROM voice_work WHERE call=? AND (delegation=? OR span=?)",
        (call, delegation, span),
    ).fetchone()
    if existing:
        return existing[0]
    if (
        not instruction.strip()
        or len(instruction) > 4000
        or not device.allows("nova.voice")
    ):
        raise ValueError("Please repeat the request briefly.")
    if (
        db.execute(
            """SELECT count(*) FROM jobs WHERE device=? AND kind='voice_work'
                  AND status IN ('queued','running')""",
            (device.id,),
        ).fetchone()[0]
        >= 12
    ):
        raise ValueError("Too many requests are pending. Try again shortly.")
    key = "vw_" + uuid4().hex
    jobs.create(
        db,
        device.id,
        "nova.voice",
        "voice_work",
        "Voice request",
        key=key,
        session=thread,
    )
    db.execute(
        """INSERT INTO voice_work(id,call,delegation,span,instruction,scopes)
                  VALUES(?,?,?,?,?,?)""",
        (key, call, delegation, span, instruction, json.dumps(device.scopes)),
    )
    # Resolve an unambiguous stop in the intake transaction, even at worker capacity.
    if re.fullmatch(
        r"(?:please )?(?:cancel (?:that|the last|my last) (?:request|job)|scratch that|never ?mind|cancel that)",
        instruction.strip().lower().rstrip(".!"),
    ):
        targets = db.execute(
            SELECT
            + """WHERE j.device=? AND j.session=? AND w.id!=?
            AND j.status IN ('queued','running') LIMIT 2""",
            (device.id, thread, key),
        ).fetchall()
        if instruction.lower().strip(" .!") in {
            "scratch that",
            "never mind",
            "nevermind",
            "cancel that",
        } and (
            len(targets) != 1
            or targets[0]["call"] != call
            or time.time() - targets[0]["created"] > 45
            or db.execute(
                """SELECT 1 FROM jobs WHERE device=? AND session=? AND id!=?
                AND (status IN ('awaiting_input','awaiting_approval') OR
                     (kind='voice_work' AND created>?)) LIMIT 1""",
                (device.id, thread, key, targets[0]["created"]),
            ).fetchone()
        ):
            # It may refer to a reminder, proposal or draft. Let the backend inspect context.
            if _wake is not None:
                _wake.set()
            return key
        if len(targets) == 1 and revise(
            db, device, targets[0]["id"], targets[0]["revision"], thread=thread
        ):
            finish(db, {"id": key}, "succeeded", "Canceled the pending request.")
        else:
            finish(
                db,
                {"id": key},
                "failed",
                "I couldn't identify one cancelable request. Check Work in Home.",
            )
    if _wake is not None:
        _wake.set()
    return key


def submit(device, thread, call, delegation, span, instruction):
    with jobs.transaction() as db:
        return enqueue(db, device, thread, call, delegation, span, instruction)


def revise(db, device, key, revision, replacement=None, thread=None):
    row = db.execute(SELECT + "WHERE w.id=?", (key,)).fetchone()
    if (
        not row
        or not allowed(row, device)
        or (thread and row["session"] != thread)
        or row["revision"] != revision
        or not row["cancelable"]
        or row["effect"]
    ):
        return None
    if replacement and (len(replacement) > 4000 or not replacement.strip()):
        return None
    jobs.change(
        db,
        key,
        "canceled",
        revision=revision,
        reason="Replaced" if replacement else "Canceled",
    )
    db.execute(
        "UPDATE voice_work SET fence=NULL,delivery='superseded' WHERE id=?", (key,)
    )
    if replacement:
        return enqueue(
            db, device, row["session"], "edit_" + key, uuid4().hex, 0, replacement
        )
    return key


def recent(device, thread, exclude="", *, before=None):
    with jobs.transaction(False) as db:
        rows = db.execute(
            SELECT
            + """WHERE j.device=? AND j.session=? AND w.id!=?
            AND j.created<=? AND j.updated>? AND j.status!='canceled' ORDER BY j.updated DESC LIMIT 8""",
            (device.id, thread, exclude, before or time.time(), time.time() - 900),
        ).fetchall()
    return [
        dict(
            id=r["id"],
            revision=r["revision"],
            status=r["status"],
            cancelable=bool(r["cancelable"]),
            request=r["instruction"][:250],
            result=(r["result"] or "")[:300],
        )
        for r in rows
        if allowed(r, device)
    ]


async def settled(device, thread, key, wait=8):
    """Give an earlier request a moment to finish so a correction can see its result."""
    deadline = time.monotonic() + wait
    while True:
        row = next((r for r in recent(device, thread) if r["id"] == key), None)
        if (
            not row
            or row["status"] not in ("queued", "running")
            or time.monotonic() >= deadline
        ):
            return row
        await asyncio.sleep(0.1)


async def control(args, ctx):
    if not ctx.session_id or not ctx.user_text:
        return {"ok": False, "error": "Choose a request in this conversation"}
    replacement = args.get("instruction")
    if (args["action"] == "amend") != bool(replacement) or args["id"] == ctx.request_id:
        return {
            "ok": False,
            "error": "Provide a complete replacement only for an amendment",
        }
    with jobs.transaction() as db:
        key = revise(
            db, ctx.device, args["id"], args["revision"], replacement, ctx.session_id
        )
    if not key:
        return {
            "ok": False,
            "error": "Request changed or execution already started. Check the result before editing.",
        }
    return {"status": "queued" if replacement else "canceled", "job_id": key}


def claim():
    now = time.time()
    with jobs.transaction() as db:
        for row in db.execute(
            SELECT + """WHERE j.status='running' AND j.lease<?""", (now,)
        ).fetchall():
            if row["effect"]:
                finish(
                    db,
                    row,
                    "outcome_unknown",
                    with_completed(
                        "Interrupted during execution. Check the result before retrying.",
                        confirmed_steps(db, row["id"]),
                    ),
                )
            else:
                jobs.change(db, row["id"], "retry_wait")
                jobs.change(db, row["id"], "queued")
        row = db.execute(
            SELECT
            + """WHERE j.status='queued' AND
           (SELECT count(*) FROM jobs active WHERE active.kind='voice_work'
            AND active.device=j.device AND active.status='running')<3
           ORDER BY j.created LIMIT 1"""
        ).fetchone()
        if not row:
            return None
        if now - row["created"] > MAX_AGE:
            finish(db, row, "failed", "Request expired before execution.")
            return None
        key = row["id"]
        jobs.change(db, key, "running")
        db.execute("UPDATE jobs SET lease=? WHERE id=?", (now + LEASE, key))
        db.execute("UPDATE voice_work SET fence=? WHERE id=?", (uuid4().hex, key))
        return dict(db.execute(SELECT + "WHERE w.id=?", (key,)).fetchone())


def valid(db, work):
    return db.execute(
        SELECT + "WHERE w.id=? AND w.fence=? AND j.status='running' AND j.lease>?",
        (work["id"], work["fence"], time.time()),
    ).fetchone()


def finish(db, row, state, message):
    db.execute(
        "UPDATE voice_work SET result=?,delivery='waiting',fence=NULL WHERE id=?",
        (message[:1200], row["id"]),
    )
    reason = {
        "proposal": "Approval requested",
        "question": "More details requested",
        "submitted": "Submitted for processing",
    }.get(state)
    jobs.change(db, row["id"], "succeeded" if reason else state, reason=reason)


async def run(work):
    from . import voice_executor

    reqctx.device_id.set(work["device"])
    reqctx.request_id.set(work["id"])
    reqctx.session_id.set(work["call"])
    audit.operation(
        "voice_claim",
        job_id=work["id"],
        duration_ms=int((time.time() - work["created"]) * 1000),
    )
    interrupted = False
    device = devices.get_active(work["device"])
    try:
        if not allowed(work, device):
            state, message = "failed", "Device access changed."
        else:
            async with asyncio.timeout(120):
                state, message = await voice_executor.execute(work, device)
    except Exception as exc:
        log.warning("Voice operation failed (%s)", type(exc).__name__)
        interrupted = True
        state, message = "failed", "I couldn't finish that request."
    with jobs.transaction() as db:
        current = valid(db, work)
        if current:
            if current["effect"] and interrupted:
                state, message = (
                    "outcome_unknown",
                    "Execution was interrupted. Check the result before retrying.",
                )
            if state != "succeeded":
                message = with_completed(message, work.get("completed"))
            finish(db, current, state, message)
    audit.operation(
        "voice_execution_finished",
        job_id=work["id"],
        status=state,
        duration_ms=int((time.time() - work["created"]) * 1000),
    )


async def supervisor():
    global _wake
    _wake = asyncio.Event()
    running = {}
    cleanup = 0
    try:
        while True:
            try:
                for key, task in list(running.items()):
                    if task.done():
                        running.pop(key)
                        if not task.cancelled():
                            task.result()
                    else:
                        with jobs.transaction(False) as db:
                            if (
                                db.execute(
                                    "SELECT status FROM jobs WHERE id=?", (key,)
                                ).fetchone()[0]
                                == "canceled"
                            ):
                                task.cancel()
                if time.time() > cleanup:
                    with jobs.transaction() as db:
                        db.execute(
                            """UPDATE voice_work SET instruction='',result=NULL,delivery='expired'
                            WHERE instruction!='' AND id IN (SELECT id FROM jobs WHERE kind='voice_work' AND updated<?)""",
                            (time.time() - 86400,),
                        )
                    cleanup = time.time() + 3600
                if len(running) < 8:
                    with jobs.transaction(False) as db:
                        ready = db.execute(
                            """SELECT 1 FROM jobs WHERE kind='voice_work' AND
                         (status='queued' OR (status='running' AND lease<?)) LIMIT 1""",
                            (time.time(),),
                        ).fetchone()
                    if ready:
                        work = claim()
                        if work:
                            running[work["id"]] = asyncio.create_task(run(work))
                            continue
            except Exception as exc:
                log.warning("Voice queue check failed (%s)", type(exc).__name__)
            try:
                await asyncio.wait_for(_wake.wait(), timeout=0.1 if running else 2)
            except TimeoutError:
                pass
            _wake.clear()
    finally:
        _wake = None
        for task in running.values():
            task.cancel()
        await asyncio.gather(*running.values(), return_exceptions=True)
