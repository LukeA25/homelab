"""Read the gym journal's stored review for Nova discussion."""
import os

import httpx


async def _read(resource):
    token = os.getenv("GYM_NOVA_TOKEN")
    if not token:
        return {"available": False, "reason": "Gym report access has not been configured."}
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(os.getenv("GYM_BASE_URL", "http://gym-app:8015") + "/api/nova/" + resource,
                                    headers={"Authorization": "Bearer " + token})
        response.raise_for_status()
        return response.json()


async def weekly_review():
    return await _read("review")


async def goals():
    central = await progress()
    if central:
        return {"goals":[dict(central,completed=central["confirmed"])]}
    return await _read("goals")


async def journal(args, ctx):
    import time
    from uuid import uuid4

    url = os.getenv("GYM_BASE_URL", "http://gym-app:8015") + "/api/events"
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(url)
        response.raise_for_status()
        events = response.json()
        active = next((row for row in reversed(events) if row["kind"] in ("start", "finish")), None)
        session = active["session"] if active and active["kind"] == "start" else None
        if not args:
            return {"revision": len(events), "active_session": session,
                    "recent": [{k: row[k] for k in ("id", "session", "kind", "at", "exercise", "load", "reps", "warm")
                                if k in row} for row in events[-12:]]}
        if "reps" in args and args.get("repeat_previous"):
            prior = next((r for r in reversed(events) if r.get("session")==session
                          and r["kind"] in ("set","finish","start","undo","correct","begin")), None)
            if not session or not prior or prior["kind"] != "set":
                return {"ok": False, "error": "No prior set in the current session."}
            args = {**{k: prior[k] for k in ("exercise","load","warm") if k in prior}, **args}
        if "reps" in args and not all(k in args for k in ("exercise","load","warm")):
            return {"ok": False, "error": "Missing set details."}
        if args["revision"] != len(events) or ("exercise" in args and session != args["session"]):
            return {"ok": False, "error": "Journal changed. Read the latest activity first."}
        key = str(uuid4())
        event = {"id": key, "session": session or key, "at": int(time.time() * 1000),
                 "kind": "set" if "exercise" in args else "weight",
                 **{k: v for k, v in args.items() if k not in ("revision", "session")}}
        response = await client.post(url, json={"event": event, "revision": len(events)})
        if response.status_code in (400, 409, 422):
            return {"ok": False, "error": "Journal rejected entry. Check activity before retrying."}
        response.raise_for_status()
        return {"id": key, "revision": response.json()["revision"]}


def import_visits(db, sessions, goal, now):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from uuid import uuid4

    zone = ZoneInfo(goal["zone"])
    for session in sessions:
        source = "gym:" + session["id"]
        day = datetime.fromtimestamp(session["at"]/1000,zone).date().isoformat()
        prior = db.execute("SELECT * FROM activities WHERE source=?",(source,)).fetchone()
        if prior:
            if prior["withdrawn"] == session["eligible"]:
                db.execute("UPDATE activities SET withdrawn=?,revision=revision+1 WHERE id=?",
                           (int(not session["eligible"]),prior["id"]))
            key = prior["id"]
        elif session["eligible"]:
            candidates = db.execute("""SELECT a.id FROM activities a JOIN activity_goals ag ON a.id=ag.activity
                WHERE ag.goal=? AND a.day=? AND a.source IS NULL AND a.withdrawn=0""",
                (goal["id"],day)).fetchall()
            if len(candidates)==1:
                key=candidates[0][0]
                db.execute("UPDATE activities SET source=?,confidence='confirmed',revision=revision+1 WHERE id=?",
                           (source,key))
            elif candidates:
                continue
            else:
                key=uuid4().hex
                db.execute("""INSERT INTO activities(id,title,day,amount,unit,confidence,revision,source,recorded)
                           VALUES(?,'Gym workout',?,1,'visit','confirmed',1,?,?)""",(key,day,source,now))
        else:
            continue
        db.execute("INSERT OR IGNORE INTO activity_goals VALUES(?,?)",(key,goal["id"]))


async def progress():
    import time
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from . import automations, goals as scoring, migrations
    if not migrations.active():
        return None
    with automations.connection() as db:
        goal = db.execute("SELECT * FROM goals WHERE source='gym' AND archived=0").fetchone()
    if not goal:
        return None
    try:
        snapshot = await _read("attendance")
    except httpx.HTTPError:
        snapshot = {}
    with automations.connection(transaction=True) as db:
        current = db.execute("SELECT * FROM goals WHERE source='gym' AND archived=0").fetchone()
        if not current or current["id"]!=goal["id"]:
            return None
        synced = "sessions" in snapshot
        if synced:
            import_visits(db,snapshot["sessions"],current,time.time())
        on=datetime.now(ZoneInfo(current["zone"])).date()
        return dict(scoring.progress(db,current,on),synced=synced)
