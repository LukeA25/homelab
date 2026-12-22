"""The TV remains the sole executor. Claims are local-date specific."""

import json
from datetime import date, datetime, time

from fastapi import APIRouter, HTTPException, Request

from . import auth, automations, nova_config

router = APIRouter()
DEFAULTS = {"1": "08:45", "2": "08:30", "3": "08:45", "4": "08:30"}


def routine(db):
    row = db.execute("SELECT record FROM wake_rules WHERE id='weekly'").fetchone()
    return json.loads(row[0]) if row else DEFAULTS.copy()


def inspect(db, day):
    row = db.execute(
        "SELECT * FROM wake_overrides WHERE day=?", (day.isoformat(),)
    ).fetchone()
    weekly = routine(db)
    return {
        "day": day.isoformat(),
        "weekly": weekly,
        "time": row["at_time"] if row else weekly.get(str(day.isoweekday())),
        "claimed": bool(row and row["claimed"]),
        "zone": str(nova_config.zone()),
    }


async def read(args, ctx):
    with automations.connection() as db:
        return inspect(db, date.fromisoformat(args["day"]))


async def change(args, ctx):
    if (
        not ctx.approval_id
        or not ctx.device.allows("home.tv")
        or not ctx.device.allows("home.lights")
    ):
        return {"ok": False, "error": "Wake approval and TV and light access required"}
    day = date.fromisoformat(args["day"])
    wall = args["time"]
    if wall != "off" and time.fromisoformat(wall).strftime("%H:%M") != wall:
        raise ValueError("Use HH:MM or off")
    with automations.connection(transaction=True) as db:
        if args["scope"] == "weekday":
            weekly = routine(db)
            weekly[str(day.isoweekday())] = wall
            db.execute(
                """INSERT INTO wake_rules VALUES('weekly',1,?)
                ON CONFLICT(id) DO UPDATE SET revision=revision+1,record=excluded.record""",
                (json.dumps(weekly),),
            )
        else:
            if (
                day < datetime.now(nova_config.zone()).date()
                or inspect(db, day)["claimed"]
            ):
                raise ValueError("Choose a future wake")
            db.execute(
                """INSERT INTO wake_overrides VALUES(?,?,1,'manual',NULL)
                ON CONFLICT(day) DO UPDATE SET at_time=excluded.at_time,revision=revision+1,
                source='manual'""",
                (str(day), wall),
            )
        return inspect(db, day)


def claim(db, now):
    state = inspect(db, now.date())
    wall = state["time"]
    if not wall or wall == "off" or state["claimed"] or now.strftime("%H:%M") < wall:
        return False
    db.execute(
        """INSERT INTO wake_overrides VALUES(?,?,1,'weekly',?)
        ON CONFLICT(day) DO UPDATE SET claimed=excluded.claimed""",
        (state["day"], wall, now.timestamp()),
    )
    return True


@router.post("/api/v2/tv-wake")
async def tv_wake(request: Request):
    if request.url.hostname != "assistant.home.arpa":
        raise HTTPException(403)
    device = await auth._home_device(request, host="assistant.home.arpa")
    if not device or not device.allows("app.home"):
        raise HTTPException(403)
    with automations.connection(transaction=True) as db:
        now = datetime.now(nova_config.zone())
        return {"day": str(now.date()), "wake": claim(db, now)}


async def link(args, ctx):
    """Authorize a single dated wake override if the named occurrence is cancelled."""
    if not ctx.approval_id or not all(
        ctx.device.allows(s) for s in ("home.lights", "home.tv", "calendar.read")
    ):
        return {"ok": False, "error": "Calendar and home permissions required"}
    with automations.connection(transaction=True) as db:
        key = "link:" + args["id"]
        if args["action"] == "unlink":
            db.execute("DELETE FROM wake_rules WHERE id=?", (key,))
            db.execute(
                "DELETE FROM wake_overrides WHERE source=? AND claimed IS NULL", (key,)
            )
            return {"status": "unlinked"}
        event = db.execute(
            "SELECT * FROM commitments WHERE id=? AND status='planned'", (args["id"],)
        ).fetchone()
        if (
            not event
            or event["revision"] != args["revision"]
            or event["title"] != args["title"]
        ):
            raise ValueError("Refresh the calendar first")
        day = datetime.fromtimestamp(event["starts"], nova_config.zone()).date()
        if (
            str(day) != args["day"]
            or time.fromisoformat(args["time"]).strftime("%H:%M") != args["time"]
        ):
            raise ValueError("Confirm the home date and wake time")
        if datetime.combine(
            day, time.fromisoformat(args["time"]), nova_config.zone()
        ) <= datetime.now(nova_config.zone()):
            raise ValueError("Choose a future wake time")
        record = dict(args, device=ctx.device.id)
        db.execute(
            "INSERT OR REPLACE INTO wake_rules VALUES(?,?,?)",
            (key, event["revision"], json.dumps(record)),
        )
        return {"status": "linked", "day": str(day)}


def cancellation(db, event):
    from . import devices

    key = "link:" + event["id"]
    link = db.execute("SELECT * FROM wake_rules WHERE id=?", (key,)).fetchone()
    if not link or link["revision"] != event["revision"]:
        return
    record = json.loads(link["record"])
    device = devices.get_active(record["device"])
    if not device or not all(
        device.allows(s)
        for s in ("home.lights", "home.tv", "home.scenes", "calendar.read")
    ):
        return
    when = datetime.combine(
        date.fromisoformat(record["day"]),
        time.fromisoformat(record["time"]),
        nova_config.zone(),
    )
    if when <= datetime.now(nova_config.zone()):
        return
    db.execute(
        "INSERT OR IGNORE INTO wake_overrides VALUES(?,?,1,?,NULL)",
        (record["day"], record["time"], key),
    )
