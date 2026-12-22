"""Gym reports use a fixed local cutoff and the corrected working-set history."""
import datetime as dt
import json
import os
from pathlib import Path
from contextlib import closing
import sqlite3
import threading
import time
import urllib.request
import urllib.error
from zoneinfo import ZoneInfo

ZONE = ZoneInfo(os.getenv("DISPLAY_TZ", "America/Chicago"))


RULES = json.loads((Path(__file__).parent / "static" / "rules.json").read_text())


def metrics(events, cutoff):
    end = int(cutoff.timestamp() * 1000)
    start = int((cutoff - dt.timedelta(days=7)).timestamp() * 1000)
    saved = {}
    finished = set()
    target = RULES["weeklyTarget"]
    sessions = {}
    weights = []
    for e in events:
        if e["at"] > end:
            continue
        kind = e["kind"]
        if kind == "start":
            sessions[e["session"]] = e
        elif kind == "weight":
            weights.append({"at":e["at"],"lb":e["load"]})
        elif kind == "set":
            saved[e["id"]] = e.copy()
        elif kind == "undo":
            saved.pop(e["target"], None)
        elif kind == "correct" and e["target"] in saved:
            saved[e["target"]].update({k:e[k] for k in ("load","warm","reps","side","failed") if k in e})
        elif kind == "finish":
            finished.add(e["session"])
        elif kind == "goal":
            target = e["target"]
    sets = [s for s in saved.values() if s["reps"]>0 and not s["warm"] and start < s["at"] <= end and s["session"] in finished]
    all_work = [s for s in saved.values() if s["reps"]>0 and not s["warm"] and s["session"] in finished]
    lifts = {}
    coverage = {}
    best = {}
    for s in sets:
        name = s["exercise"]
        lifts[name] = lifts.get(name, 0) + 1
        for category in ("direct", "indirect"):
            for muscle in s.get(category,RULES[category+"Targets"].get(name, [])):
                entry = coverage.setdefault(muscle, {"direct":0, "indirect":0})
                entry[category] += 1
        if s.get("side","Both")=="Both" and name in RULES["priorityLifts"][:2] and 2 <= s["reps"] <= 8:
            estimate = s["load"]*(1+s["reps"]/30)
            best[name] = max(best.get(name,0),estimate)
    periods = {}
    for days in (7,28,90,None):
        since = int((cutoff-dt.timedelta(days=days)).timestamp()*1000) if days else 0
        sample = [s for s in all_work if s["at"] > since]
        periods[str(days or "all")] = {"working_sets":len(sample), "workouts":len({s["session"] for s in sample})}
    return {"from": (cutoff-dt.timedelta(days=7)).isoformat(), "through":cutoff.isoformat(),
            "workouts":len({s["session"] for s in sets}), "weekly_target":target,
            "working_sets":len(sets), "sets_by_exercise":lifts,"coverage":coverage,
            "best_estimated_1rm_lb":best,"periods":periods,
            "bodyweight_lb":[w for w in weights if w["at"]>start],
            "planned_exercises":sum(len(s["plan"]) for s in sessions.values() if s["at"]>start and s["session"] in finished)}



def read_events(db):
    return [json.loads(r[0]) for r in db.execute("select payload from events order by revision")]


def post(url, token, payload):
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={
        "Authorization":"Bearer " + token, "Content-Type":"application/json"})
    with urllib.request.urlopen(request, timeout=35) as response:
        return json.load(response)


def coach_facts(events, cutoff):
    facts = metrics(events,cutoff)
    routines = dict(RULES["templates"])
    availability = []
    for e in events:
        if e["kind"] == "template":
            if e.get("archived"):
                routines.pop(e["name"],None)
            else:
                routines[e["name"]] = e["plan"]
        if e["kind"] == "availability":
            availability = e["windows"]
    facts["routines"] = routines
    facts["upcoming_windows"] = [w for w in availability if w["at"]>=cutoff.timestamp()*1000]
    facts["evidence"] = {i:r["title"] for i,r in RULES["references"].items()}
    return facts


def coach(question, facts):
    token = os.getenv("OPENAI_API_KEY")
    if not token:
        raise RuntimeError("Configure OPENAI_API_KEY to enable the coach.")
    result = post("https://api.openai.com/v1/chat/completions", token, {
        "model": os.getenv("GYM_MODEL","gpt-4.1-mini"),
        "messages":[{"role":"system","content":"You are a strength training coach. Use only the supplied journal facts. Explain sparse data. Strength first, shoulders secondary. Direct working sets require 48 hours before the next session for that muscle. Preserve heavy rest. Never claim changes have been made. Return JSON with answer (plain text) and optional weekly_target (integer 1-7) only when the user asks to change attendance. Provide a citations array of applicable IDs from the supplied evidence. If asked to revise a specific saved routine, include routine_proposal with its name and a plan consisting only of existing exercise/target rows from that routine, reordered or shortened. Do not diagnose or invent citations."},
                    {"role":"user","content":json.dumps({"journal":facts,"question":question})}],
        "response_format":{"type":"json_object"}})
    answer = json.loads(result["choices"][0]["message"]["content"])
    if not isinstance(answer.get("answer"), str) or not answer["answer"].strip():
        raise ValueError("Empty coach response")
    target = answer.get("weekly_target")
    proposal = answer.get("routine_proposal")
    if isinstance(proposal,dict):
        name = proposal.get("name")
        original = facts.get("routines",{}).get(name) if isinstance(name,str) else None
        plan = proposal.get("plan")
        if not (original and isinstance(plan,list) and 0<len(plan)<=len(original)
                and all(row in original for row in plan)
                and len({row[0] for row in plan})==len(plan)):
            proposal = None
    else:
        proposal = None
    raw_ids = answer.get("citations",[])
    citations = [str(i) for i in raw_ids if str(i) in RULES["references"]] if isinstance(raw_ids,list) else []
    return {"answer":answer["answer"][:6000],"citations":citations,"routine_proposal":proposal, "weekly_target":target if type(target)==int and 1<=target<=7 else None}


def schema(db):
    db.execute("create table if not exists reviews(period text primary key, report text not null, delivered integer default 0)")


def service_tick(path, now):
    sunday = now.date()-dt.timedelta(days=(now.weekday()+1)%7)
    cutoff = dt.datetime.combine(sunday,dt.time(9,45),tzinfo=ZONE)
    if now < cutoff:
        return
    period = sunday.isoformat()
    with closing(sqlite3.connect(path)) as db, db:
        existing = db.execute("select delivered from reviews where period=?", (period,)).fetchone()
        if not existing:
            facts = metrics(read_events(db), cutoff)
            if os.getenv("OPENAI_API_KEY"):
                summary = coach("Review the trailing seven days. Give two actionable observations.",facts)["answer"]
            else:
                summary = f"{facts['workouts']} completed workouts and {facts['working_sets']} working sets in the seven days ending Sunday at 09:45."
            db.execute("insert or ignore into reviews(period,report) values (?,?)",(period,json.dumps({**facts,"summary":summary})))
            db.commit()
        due = cutoff+dt.timedelta(minutes=15)
        first_period = os.getenv("GYM_NOTIFY_FIRST_SUNDAY")
        if first_period and sunday < dt.date.fromisoformat(first_period):
            return
        if now < due or not os.getenv("GYM_OUTBOX_TOKEN"):
            return
        db.execute("begin immediate")
        if db.execute("select delivered from reviews where period=?",(period,)).fetchone()[0]:
            return
        # Retry the same period after a lost response. NOVA deduplicates by period.
        db.commit()
        response = post("http://assistant:8000/api/v2/notifications/submit",
                        os.environ["GYM_OUTBOX_TOKEN"], {"period": period})
        if response.get("queued") is True:
            db.execute("update reviews set delivered=1 where period=?", (period,))



def run_scheduler(path):
    def loop():
        while True:
            try:
                service_tick(path,dt.datetime.now(ZONE))
            except Exception:
                # Keep provider response bodies and credentials out of logs.
                print("Gym review pending. Retrying on the next scheduler tick.", flush=True)
            time.sleep(60)
    threading.Thread(target=loop,daemon=True).start()


def goals(events, now):
    monday = now.replace(hour=0,minute=0,second=0,microsecond=0) - dt.timedelta(days=now.weekday())
    current = metrics(events,now)
    local_start = int(monday.timestamp()*1000)
    now_ms = int(now.timestamp()*1000)
    session_ids = {e["session"] for e in events if e["kind"]=="start" and local_start<=e["at"]<=now_ms}
    week = metrics([e for e in events if e["session"] in session_ids and e["at"]<=now_ms], now)
    return {"goals":[{"id":"weekly-attendance","source":"gym","title":"Weekly gym attendance",
                      "target":current["weekly_target"],"completed":week["workouts"],
                      "starts_at":monday.isoformat(),"ends_at":(monday+dt.timedelta(days=7)).isoformat()}]}


def attendance(events):
    """Minimal, correction-aware projection for NOVA, without exercise details."""
    starts = {}
    finished = set()
    sets = {}
    for event in events:
        kind = event["kind"]
        if kind == "start":
            starts[event["session"]] = event["at"]
        elif kind == "finish":
            finished.add(event["session"])
        elif kind == "set":
            sets[event["id"]] = event.copy()
        elif kind == "undo":
            sets.pop(event["target"], None)
        elif kind == "correct" and event["target"] in sets:
            entry = sets[event["target"]]
            for key in ("reps","warm"):
                if key in event:
                    entry[key] = event[key]
    valid = {e["session"] for e in sets.values() if e["reps"]>0 and not e["warm"]}
    return {"revision":len(events),
            "targets":[{k:e[k] for k in ("id","target","at")} for e in events if e["kind"]=="goal"],
            "sessions":[{"id":key,"at":at,"eligible":key in valid}
        for key,at in starts.items() if key in finished]}
