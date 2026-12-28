"""One scoped, as-of view of a day or week. Plans, activity and gaps stay separate."""

import asyncio
import json
import re
from datetime import datetime, time, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo

from . import automations, availability, calendar_events, context_files, goals, gym, homework, schedule

STALE = 1800
WAKING = time(9), time(22)


class Sources:
    """Live adapters. The simulation replaces these with fixtures."""

    calendar = staticmethod(calendar_events.snapshot)
    gym = staticmethod(gym.progress)

    @staticmethod
    async def homework():
        return await homework.list_assignments(limit=60)


async def optional(call):
    try:
        return await asyncio.wait_for(call(), 10)
    except Exception:
        return None


def words(text):
    return {w for w in re.findall(r"[a-z]{3,}", text.casefold())} - {"the", "and", "for", "with", "session"}


def at_risk(goal, on, evening):
    """A deterministic hint for the model. Missing evidence never counts as failure."""
    if goal["state"] in ("met", "excused", "inactive") or goal["target"] is None:
        return False
    remaining = goal["target"] - goal["confirmed"] - goal["tentative"]
    if remaining <= 0:
        return False
    if goal["cadence"] == "day":
        return evening
    last = datetime.fromisoformat(goal["last"]).date()
    days = (last - on).days + 1 - int(evening)
    if goal["cadence"] != "week":
        return 0 <= days <= 3
    if goal["metric"] == "frequency":
        # Useful only while the week can still be saved. The weekly review covers the rest.
        return days - 1 < remaining <= days
    if goal["metric"] in ("boolean", "milestone"):
        return days <= 2
    return goal["confirmed"] / goal["target"] < (7 - days) / 7 - 0.3


def calendar(db, snapshot, zone, first, last, now):
    result = {"state": "unavailable", "events": [], "changes": []}
    if not snapshot:
        return result
    observed = availability.stamp(snapshot["updated_at"])
    covered = availability.stamp(snapshot["start"]), availability.stamp(snapshot["end"])
    result["state"] = "stale" if now - observed > STALE else "ok"
    result["observed"] = datetime.fromtimestamp(observed, zone).isoformat()
    if covered[0] > first or covered[1] < last:
        result["covered_through"] = datetime.fromtimestamp(covered[1], zone).isoformat()
    for item in snapshot["events"]:
        start, end = availability.stamp(item["start"]), availability.stamp(item["end"])
        if end <= first or start >= last or len(result["events"]) >= 60:
            continue
        result["events"].append({
            "ref": "event:" + item["id"], "title": item["title"][:160], "calendar": item.get("calendar"),
            "start": datetime.fromtimestamp(start, zone).isoformat(),
            "end": datetime.fromtimestamp(end, zone).isoformat(),
            "all_day": bool(item.get("all_day")), "free": bool(item.get("transparent")),
        })
    for row in db.execute(
        """SELECT id,title,starts,ends,status FROM commitments WHERE status IN ('missing','cancelled')
        AND ends>? AND starts<? ORDER BY starts LIMIT 20""", (first, last)):
        result["changes"].append({
            "ref": "event:" + row["id"], "title": row["title"],
            "start": datetime.fromtimestamp(row["starts"], zone).isoformat(),
            "end": datetime.fromtimestamp(row["ends"], zone).isoformat(),
            "status": "cancelled" if row["status"] == "cancelled" else "unconfirmed change",
        })
    return result


def place(db, device, now, zone):
    if not device.allows("location.read") or not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='place_reports'").fetchone():
        return {"state": "unknown"}
    row = db.execute("SELECT * FROM place_reports WHERE place='home' ORDER BY observed DESC LIMIT 1").fetchone()
    if not row or not 0 <= now - row["observed"] <= 43200:
        return {"state": "unknown"}
    return {"state": "home" if row["transition"] == "arrive" else "away",
            "observed": datetime.fromtimestamp(row["observed"], zone).isoformat()}


def blocks(events, start, end):
    """Merge busy time. All-day and free events do not occupy an hour."""
    return [(availability.stamp(e["start"]), availability.stamp(e["end"])) for e in events
            if not e["all_day"] and not e["free"]
            and availability.stamp(e["end"]) > start and availability.stamp(e["start"]) < end]


def spans(pairs, zone):
    return [{"start": datetime.fromtimestamp(a, zone).isoformat(), "end": datetime.fromtimestamp(b, zone).isoformat(),
             "minutes": round((b - a) / 60)} for a, b in pairs]


async def gather(device, kind, now, sources=None, day=None):
    """kind is morning, evening, adaptive, weekly or day. The caller supplies the clock."""
    sources = sources or Sources
    evening = kind == "evening"
    work = await optional(sources.homework) if device.allows("homework.read") else None
    # Imports recent gym visits before goals are scored.
    attendance = await optional(sources.gym) if device.allows("gym.read") else None
    snapshot = sources.calendar() if device.allows("calendar.read") else None
    with automations.connection() as db:
        zone = schedule.zone_for(db)
        local = datetime.fromtimestamp(now, zone)
        today = day or local.date()
        start = datetime.combine(today, time.min, zone)
        begin = start - timedelta(days=6 if kind == "weekly" else 0)
        finish = datetime.combine(today + timedelta(days=8 if kind == "weekly" else 1), time.min, zone)
        agenda = calendar(db, snapshot, zone, begin.timestamp(), finish.timestamp(), now)
        if not device.allows("calendar.read"):
            agenda["state"] = "not permitted"
        result = {
            "kind": kind, "now": local.isoformat(), "zone": str(zone), "day": str(today),
            "weekday": f"{today:%A}", "calendar": agenda, "location": place(db, device, now, zone),
        }
        scored = []
        for goal in db.execute("SELECT * FROM goals WHERE archived=0 ORDER BY title LIMIT 30"):
            if goal["source"] == "gym" and not device.allows("gym.read"):
                continue
            on = today if day else datetime.fromtimestamp(now, ZoneInfo(goal["zone"])).date()
            item = goals.progress(db, goal, on)
            entry = {"ref": "goal:" + goal["id"], "title": goal["title"], "intention": goal["intention"],
                     **{k: item[k] for k in ("metric", "unit", "cadence", "target", "confirmed", "tentative",
                                             "state", "last")}}
            entry["at_risk"] = at_risk(item, on, evening)
            if goal["source"] == "gym":
                entry["source_current"] = bool(attendance and attendance.get("synced"))
            if kind == "weekly" and goal["cadence"] == "week":
                past = goals.progress(db, goal, on - timedelta(days=7))
                entry["previous_week"] = {k: past[k] for k in ("confirmed", "target", "state")}
            scored.append(entry)
        result["goals"] = scored
        result["activities"] = [dict(r) | {"ref": "activity:" + r["ref"]} for r in db.execute(
            """SELECT id AS ref,title,day,amount,unit,confidence,CASE WHEN source IS NULL THEN 'reported'
            ELSE 'app' END AS origin FROM activities WHERE withdrawn=0 AND day BETWEEN ? AND ?
            AND (source IS NULL OR ?) ORDER BY day DESC,recorded DESC LIMIT 60""",
            (str(begin.date()), str(today), device.allows("gym.read")))]
        result["tasks"] = [dict(r) | {"ref": "task:" + r["ref"]} for r in db.execute(
            """SELECT id AS ref,title,day,deadline,minutes,priority,status FROM tasks
            WHERE status='open' OR completed>=? ORDER BY status='done',day IS NULL,day,deadline LIMIT 40""",
            (begin.timestamp(),))]
        result["plans"] = [dict(r) for r in db.execute(
            "SELECT local_day AS day,instruction FROM automation_plans WHERE local_day BETWEEN ? AND ? LIMIT 9",
            (str(today), str(finish.date())))]
        result["standing_rules"] = [r["instruction"] for r in automations.load(db).values()][:20]
        result["recent_checkins"] = [dict(r) for r in db.execute(
            """SELECT d.kind,d.local_day AS day,d.action,d.title,i.state FROM pass_decisions d
            LEFT JOIN invitations i ON i.id=d.event WHERE d.mode='on' AND d.action='invite' AND d.decided>?
            ORDER BY d.decided DESC LIMIT 8""", (now - 7 * 86400,))]
    result["homework"] = {"state": "ok" if work else "unavailable" if device.allows("homework.read")
                          else "not permitted", "open": [
        {"ref": "homework:" + str(a["id"]), "title": a["title"], "course": a["course"], "due": a["due"],
         "minutes": a["estimateMinutes"]} for a in (work or {}).get("assignments", []) if not a["done"]][:25]}
    if device.allows("nova.profile"):
        result["profile"] = context_files.read("profile")[:2500]
    if device.allows("nova.memory"):
        result["preferences"] = context_files.read("user_model")[:2000]
    measure(result, now, zone, today, evening)
    return result


def measure(result, now, zone, today, evening):
    """Free time and flags are arithmetic. The model never has to calculate them."""
    events = result["calendar"]["events"]
    known = result["calendar"]["state"] == "ok"
    opening, closing = (datetime.combine(today, t, zone).timestamp() for t in WAKING)
    busy = blocks(events, opening, closing)
    flags = {}
    if known:
        cursor = max(now, opening)
        free = availability.windows(cursor, closing, busy, 30, 0, 0) if cursor < closing else []
        result["free_today"] = spans(free, zone)
        timed = sorted((e for e in events if not e["all_day"] and not e["free"]
                        and availability.stamp(e["end"]) > now), key=lambda e: availability.stamp(e["start"]))
        reach = None
        for item in timed:
            if reach and availability.stamp(item["start"]) < availability.stamp(reach["end"]):
                flags["conflict:" + "+".join(sorted((reach["ref"], item["ref"])))] = (
                    f"{reach['title']} overlaps {item['title']}")
            if not reach or availability.stamp(item["end"]) > availability.stamp(reach["end"]):
                reach = item
        for change in result["calendar"]["changes"]:
            if change["status"] == "cancelled" and availability.stamp(change["end"]) > now and not evening:
                flags["opened:" + change["ref"]] = change["title"] + " was cancelled"
        for item in result["homework"]["open"] + [t for t in result["tasks"] if t["status"] == "open"]:
            due = item.get("due") or item.get("deadline")
            if not due or not item["minutes"]:
                continue
            limit = datetime.fromisoformat(due)
            if len(due) == 10:
                limit = datetime.combine(limit.date(), time(23, 59))
            limit = (limit if limit.tzinfo else limit.replace(tzinfo=zone)).timestamp()
            if now < limit < closing + 7200:
                room = sum(max(0, min(b, limit) - a) for a, b in free) / 60
                if item["minutes"] > room:
                    flags["deadline:" + item["ref"]] = (
                        f"{item['title']} needs {item['minutes']} min, {round(room)} min free before it is due")
    for goal in result["goals"]:
        if goal["at_risk"]:
            flags["goal:" + goal["ref"]] = (
                f"{goal['title']} has {goal['confirmed']:g} of {goal['target']:g} {goal['unit']} confirmed, "
                f"period ends {goal['last']}")
    if evening or now >= closing or result["kind"] == "day":
        logged = [words(a["title"]) for a in result["activities"] if a["day"] == str(today)]
        for item in events:
            if item["all_day"] or not opening - 14400 < availability.stamp(item["end"]) <= now:
                continue
            for goal in result["goals"]:
                shared = words(goal["title"]) & words(item["title"])
                if shared and goal["state"] not in ("met", "excused") and not any(shared & seen for seen in logged):
                    flags["unconfirmed:" + item["ref"]] = f"{item['title']} was planned. No activity is recorded"
        if known and now > opening:
            gaps = availability.windows(opening, min(now, closing), busy, 120, 0, 0)
            result["unrecorded_time"] = spans(gaps, zone)
    result["flags"] = flags


def fingerprint(result):
    """Changes only when a relevant fact changes, never because the clock moved."""
    facts = {
        "events": [(e["ref"], e["start"], e["end"], e["title"]) for e in result["calendar"]["events"]],
        "changes": [(e["ref"], e["status"]) for e in result["calendar"]["changes"]],
        "goals": [(g["ref"], g["target"], g["confirmed"], g["tentative"], g["state"]) for g in result["goals"]],
        "tasks": [(t["ref"], t["status"], t["day"], t["deadline"], t["minutes"]) for t in result["tasks"]],
        "homework": [(h["ref"], h["due"], h["minutes"]) for h in result["homework"]["open"]],
        "plans": result["plans"], "rules": result["standing_rules"], "location": result["location"]["state"],
    }
    return sha256(json.dumps(facts, sort_keys=True, default=str).encode()).hexdigest()[:24]


def references(result):
    groups = (result["calendar"]["events"], result["calendar"]["changes"], result["goals"],
              result["activities"], result["tasks"], result["homework"]["open"])
    return {item["ref"]: item for group in groups for item in group}


async def review(args, ctx):
    """What happened on a day, with sources and unknowns."""
    import time as clock
    from datetime import date

    if not ctx.device.allows("planning.read"):
        return {"ok": False, "error": "Planning access required"}
    now = clock.time()
    try:
        day = date.fromisoformat(args["day"]) if args.get("day") else None
    except ValueError:
        return {"ok": False, "error": "Use an ISO date"}
    result = await gather(ctx.device, "day", now, day=day)
    for key in ("profile", "preferences", "standing_rules", "recent_checkins"):
        result.pop(key, None)
    result["reading"] = ("Calendar events are plans. Activities are recorded actions. Unrecorded time is unknown. "
                         "Say which source supports each statement and never infer attendance.")
    return result
