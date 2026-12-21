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
                    "recent": [{k: row[k] for k in ("id", "session", "kind", "at", "exercise", "load", "reps")
                                if k in row} for row in events[-12:]]}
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
