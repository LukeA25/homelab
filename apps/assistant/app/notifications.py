"""Durable Nova notification outbox and phone-reported Focus state."""

from contextlib import closing
import os
import secrets
import hmac
from typing import Literal
from datetime import date, datetime, timedelta
import time

import httpx
from fastapi import APIRouter, Header, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, Field, StrictBool

from . import audit, nova_config, store
from . import signals, devices, migrations
from .auth import require

router = APIRouter()
PLAN_PENDING = """EXISTS (SELECT 1 FROM personal_reminders r
    JOIN automation_plans p ON p.local_day=r.local_day
    LEFT JOIN planner_runs run ON run.local_day=r.local_day
    WHERE r.id=notifications.event AND r.rule_id IS NOT NULL AND r.id NOT LIKE 'slot-%'
    AND (run.status IS NULL OR run.status<>'done'))"""


class FocusReport(BaseModel):
    enabled: StrictBool
    observed_at: AwareDatetime


def schema(db):
    migrations.push_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS focus (
        id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL, observed REAL NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS notifications (
        event TEXT PRIMARY KEY, day TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
        status TEXT NOT NULL, attempted REAL, accepted INTEGER, failed INTEGER)""")


def record_homework(db, job, count, now):
    schema(db)
    personal = db.execute("SELECT 1 FROM sqlite_master WHERE name='personal_reminders'").fetchone()
    exclude = "AND event NOT IN (SELECT id FROM personal_reminders)" if personal else ""
    db.execute(f"UPDATE notifications SET status=? WHERE day=? AND status='queued' AND event NOT LIKE 'gym:%' AND event NOT LIKE 'sample:%' {exclude}",
               ("superseded" if count else "cancelled", job["local_day"]))
    if count:
        db.execute("""INSERT INTO notifications(event,day,created,expires,status)
            VALUES(?,?,?,?,'queued')""", (job["id"], job["local_day"], now, job["expires"]))


def focus(db, now):
    row = db.execute("SELECT * FROM focus WHERE id=1").fetchone()
    if not row or now - row["observed"] >= nova_config.load()["focus_freshness_hours"] * 3600:
        return "unknown"
    return "on" if row["enabled"] else "off"


@router.put("/api/dnd")
def report(body: FocusReport, device=Depends(require("notifications.dnd"))):
    observed = body.observed_at.timestamp()
    now = time.time()
    if observed > now + 5:
        raise HTTPException(422, "Observation is in the future")
    with closing(store.connect("events.db")) as db:
        schema(db)
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("""INSERT INTO focus VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET
            enabled=excluded.enabled, observed=excluded.observed WHERE excluded.observed>focus.observed
            OR (excluded.observed=focus.observed AND excluded.enabled=1)""", (body.enabled, observed))
        if changed.rowcount:
            signals.record(db, device, "focus", f"{device.id}:{observed}:{body.enabled}", observed, now,
                           enabled=body.enabled)
        db.commit()
        state = focus(db, now)
    audit.operation("focus_report", state=state)
    return {"state": state}


@router.get("/api/dnd")
def inspect_focus(device=Depends(require("notifications.dnd"))):
    with closing(store.connect("events.db")) as db:
        schema(db)
        return {"state": focus(db, time.time())}


@router.get("/api/notifications")
def history(device=Depends(require("notifications.read"))):
    with closing(store.connect("events.db")) as db:
        schema(db)
        return [dict(row) for row in db.execute("SELECT * FROM notifications ORDER BY created DESC LIMIT 50")]


class Selection(BaseModel):
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class Enrollment(Selection):
    expires: int
    proof: str = Field(pattern=r"^[0-9a-f]{64}$")


home = require("app.home", home_session=True)


@router.get("/api/v2/notifications/settings")
def settings_view(device=Depends(home)):
    with closing(store.connect("events.db")) as db:
        schema(db)
        row = db.execute("SELECT fingerprint FROM push_primary WHERE device=?", (device.id,)).fetchone()
        observed = db.execute("SELECT observed FROM focus WHERE id=1").fetchone()
        return {"primary": row[0] if row else None, "focus": focus(db, time.time()),
                "observed": observed[0] if observed else None,
                "queued": db.execute("SELECT COUNT(*) FROM notifications WHERE status='queued'").fetchone()[0]}


@router.put("/api/v2/notifications/primary")
def select_primary(body: Enrollment, device=Depends(home)):
    key = os.getenv("NOVA_PUSH_TOKEN", "")
    message = f"primary:{device.id}:{body.fingerprint}:{body.expires}"
    proof = hmac.new(key.encode(), message.encode(), "sha256").hexdigest()
    if not key or body.expires <= time.time() or not secrets.compare_digest(proof, body.proof):
        raise HTTPException(403, "Select the current installation again")
    with closing(store.connect("events.db")) as db:
        schema(db)
        db.execute("INSERT OR REPLACE INTO push_primary VALUES(1,?,?)", (device.id, body.fingerprint))
    return {"ok": True}


@router.delete("/api/v2/notifications/primary")
def clear_primary(body: Selection, device=Depends(home)):
    with closing(store.connect("events.db")) as db:
        schema(db)
        db.execute("DELETE FROM push_primary WHERE device=? AND fingerprint=?", (device.id, body.fingerprint))
    return {"ok": True}


class Intent(BaseModel):
    decision: Literal["yes", "no"]


def read_card(db, key, device):
    from . import schedule
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='personal_reminders'").fetchone():
        raise HTTPException(404, "Check-in unavailable")
    schedule.schema(db)
    migrations.push_schema(db)
    row = db.execute("""SELECT c.id, c.expires, c.decision, r.title, r.body, r.mode,
        coalesce(d.interaction,c.event) AS interaction,i.state
        FROM reminder_cards c JOIN personal_reminders r ON r.id=c.event
        LEFT JOIN event_details d ON d.id=c.event
        LEFT JOIN invitations i ON i.id=coalesce(d.interaction,c.event)
        WHERE c.id=? AND c.device=?""", (key, device.id)).fetchone()
    if row is None or not device.allows("app.home"):
        raise HTTPException(404, "Check-in unavailable")
    return dict(row) | {"expired": row["expires"] <= time.time() or row["state"] in ("completed","expired","canceled")}


@router.get("/api/v2/notifications/cards/{key}")
def card(key: str, device=Depends(home)):
    with closing(store.connect("events.db")) as db:
        return read_card(db, key, device)


@router.post("/api/v2/notifications/cards/{key}")
def respond(key: str, body: Intent, device=Depends(home)):
    with closing(store.connect("events.db")) as db:
        db.execute("BEGIN IMMEDIATE")
        current = read_card(db, key, device)
        if current["mode"] != "question" or current["expired"] or current["decision"]:
            return current
        db.execute("UPDATE reminder_cards SET decision=?,answered=? WHERE id=?",
                   (body.decision, time.time(), key))
        if current["state"]:
            from . import invitations
            invitations.decision(db,current["interaction"],device.id,
                "complete" if body.decision=="yes" else "decline",time.time())
        result = read_card(db, key, device)
        db.commit()
        return result


class GymReview(BaseModel):
    period: date


@router.post("/api/v2/notifications/submit")
def submit_review(body: GymReview, authorization: str = Header(default="")):
    token = os.getenv("GYM_OUTBOX_TOKEN")
    if not token or not secrets.compare_digest(authorization, "Bearer " + token):
        raise HTTPException(401, "Unauthorized")
    today = datetime.now(nova_config.zone()).date()
    if body.period != today - timedelta(days=(today.weekday() + 1) % 7):
        raise HTTPException(422, "Expected current review period")
    key = "gym:" + body.period.isoformat()
    with closing(store.connect("events.db")) as db:
        schema(db)
        now = time.time()
        db.execute("INSERT OR IGNORE INTO notifications(event,day,created,expires,status) VALUES(?,?,?,?,'queued')",
                   (key, today.isoformat(), now, now + 86400))
    return {"queued": True, "event": key}


def queue_app_samples():
    """Queue a temporary pair for operator validation without changing app records."""
    now = time.time()
    day = datetime.fromtimestamp(now, nova_config.zone()).date().isoformat()
    batch = secrets.token_hex(8)
    events = [f"sample:{app}:{batch}" for app in ("homework", "gym")]
    with closing(store.connect("events.db")) as db, db:
        schema(db)
        db.execute("BEGIN IMMEDIATE")
        primary = db.execute("SELECT device FROM push_primary").fetchone()
        device = devices.get_active(primary["device"]) if primary else None
        if not device or not all(device.allows(scope) for scope in ("app.home", "app.homework", "app.gym")):
            raise RuntimeError("Select an iPhone with access to Home, Homework and Gym")
        db.executemany("INSERT INTO notifications(event,day,created,expires,status) VALUES(?,?,?,?,'queued')",
                       [(event, day, now, now + 3600) for event in events])
    return events


async def release(check_homework, zone):
    token = os.getenv("NOVA_PUSH_TOKEN")
    destination, target = "nova", "/homework/"
    now = time.time()
    with closing(store.connect("events.db")) as db:
        schema(db)
        db.execute("UPDATE notifications SET status='expired' WHERE status='queued' AND expires<=?", (now,))
        if not token or focus(db, now) != "off":
            return
        has_personal = db.execute("SELECT 1 FROM sqlite_master WHERE name='personal_reminders'").fetchone()
        ready = f"""AND NOT ({PLAN_PENDING}) AND NOT EXISTS (SELECT 1 FROM personal_reminders p
            WHERE p.id=notifications.event AND p.due>?)""" if has_personal else ""
        row = db.execute(f"SELECT * FROM notifications WHERE status='queued' {ready} ORDER BY created LIMIT 1", (now,) if has_personal else ()).fetchone()
    if row is None:
        return
    sample = row["event"].startswith(("sample:homework:", "sample:gym:"))
    gym = row["event"].startswith(("gym:", "sample:gym:"))
    personal = False
    if has_personal:
        with closing(store.connect("events.db")) as db:
            personal = db.execute("SELECT 1 FROM personal_reminders WHERE id=?", (row["event"],)).fetchone() is not None
    remaining = True if personal or gym or sample else await check_homework(row["day"], zone)
    with closing(store.connect("events.db")) as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        current = db.execute("SELECT * FROM notifications WHERE event=? AND status='queued'",(row["event"],)).fetchone()
        if not current or current["created"]!=row["created"] or current["expires"]!=row["expires"]:
            return
        if focus(db, now) != "off" or row["expires"] <= now:
            return
        primary = db.execute("SELECT * FROM push_primary").fetchone()
        if remaining:
            device = devices.get_active(primary["device"]) if primary else None
            scope = "app.gym" if gym else "app.home" if personal else "app.homework"
            if not device or not device.allows("app.home") or not device.allows(scope):
                return
        if sample:
            app = "Gym" if gym else "Homework"
            target = "/gym/" if gym else "/homework/"
            payload = {"title": f"{app} test notification", "body": f"Tap to open {app} in NOVA Home.",
                       "tag": row["event"]}
        elif gym:
            target = "/gym/"
            payload = {"title": "Weekly gym review", "body": "Open Progress in Gym for your review.",
                       "tag": row["event"]}
        elif personal:
            if db.execute(f"SELECT 1 FROM notifications WHERE event=? AND {PLAN_PENDING}", (row["event"],)).fetchone():
                return
            reminder = db.execute("SELECT * FROM personal_reminders WHERE id=? AND status='queued'",
                                  (row["event"],)).fetchone()
            if reminder is None or reminder["due"]>now:
                return
            from . import schedule, event_runs, passes
            schedule.schema(db)
            if passes.recheck(db, row["event"], now):
                db.commit()
                return
            details = db.execute("SELECT * FROM event_details WHERE id=?",(row["event"],)).fetchone()
            if details and details["interaction"]:
                if not event_runs.eligible(db,details,now):
                    db.commit()
                    return
                if not db.execute("SELECT 1 FROM invitations WHERE id=? AND device=?",
                                  (details["interaction"],device.id)).fetchone():
                    db.execute("UPDATE notifications SET status='cancelled' WHERE event=?",(row["event"],))
                    db.execute("UPDATE personal_reminders SET status='cancelled' WHERE id=?",(row["event"],))
                    db.commit()
                    return
            db.execute("UPDATE personal_reminders SET status='unknown' WHERE id=?", (row["event"],))
            destination, target = "nova", "/"
            if reminder["mode"] in ("conversation", "question"):
                key = secrets.token_hex(16)
                db.execute("INSERT INTO reminder_cards(id,event,device,expires) VALUES(?,?,?,?)",
                           (key, row["event"], device.id, row["expires"]))
                target = "/?checkin=" + key
            payload = {"title": reminder["title"], "body": reminder["body"], "tag": row["event"]}
        else:
            payload = {"title": "Homework due tonight", "body": "Open Homework to see what’s due.",
                       "tag": "homework-" + row["day"]}
        # Mark the attempt before handing off. A crash or timeout has an unknown outcome.
        claimed = db.execute("""UPDATE notifications SET status=?, attempted=?
            WHERE event=? AND status='queued'""", ("unknown" if remaining else "cancelled", now, row["event"]))
        if not claimed.rowcount:
            return
        db.commit()
        if not remaining:
            return
        async with httpx.AsyncClient(timeout=12) as client:
            result = await client.post("http://notify:8000/api/send",
                headers={"Authorization": f"Bearer {token}"},
                json={"fingerprint": primary["fingerprint"], "app": destination, "url": target, "ttl": 0, **payload})
            if 400 <= result.status_code < 500:
                counts = {"delivered": 0, "failed": 1}
            else:
                result.raise_for_status()
                counts = result.json()
        accepted, failed = counts["delivered"], counts["failed"]
        status = ("submitted" if accepted else "unknown" if counts.get("unknown")
                  else "failed" if failed or counts.get("removed") else "no_subscribers")
        db.execute("BEGIN IMMEDIATE")
        if personal:
            if accepted:
                from . import invitations
                invitations.submitted(db,row["event"],device.id,time.time())
            db.execute("UPDATE personal_reminders SET status=? WHERE id=? AND status='unknown'",
                       ("completed" if accepted else status, row["event"]))
        db.execute("UPDATE notifications SET status=?,accepted=?,failed=? WHERE event=?",
                   (status, accepted, failed, row["event"]))
        db.commit()
