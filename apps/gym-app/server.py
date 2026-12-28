"""Single-user journal. Bind a trusted loopback or gated proxy only."""
import json
import hmac
import datetime as dt
import reviews
import math
import os
from contextlib import closing
import sqlite3
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).parent / "static"
DB = os.environ.get("GYM_DB", "/tmp/gym-dev.db")


def initialize():
    with closing(sqlite3.connect(DB)) as db, db:
        version = db.execute("pragma user_version").fetchone()[0]
        if version not in (0, 1):
            raise RuntimeError("Unsupported journal version")
        db.execute("create table if not exists events (revision integer primary key, id text unique, payload text not null)")
        reviews.schema(db)
        db.execute("create index if not exists session_events on events(json_extract(payload, '$.session'))")
        db.execute("pragma user_version=1")
    mode = os.getenv("GYM_MAINTENANCE", "").strip()
    if mode:
        import session_maintenance as maintenance

        maintenance.run(mode, Path(DB))


def append(event, revision):
    return append_batch([event], revision)


def append_batch(events, revision):
    """The client cursor counts retained rows. Maintenance can leave holes in SQL keys."""
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("begin immediate")
        latest = db.execute("SELECT count(*) FROM events").fetchone()[0]
        if len(events) == 1:
            event = events[0]
            prior = db.execute("SELECT revision,payload FROM events WHERE id=?", (event["id"],)).fetchone()
            if prior:
                if json.loads(prior[1]) != event:
                    return 409, None
                position = db.execute("SELECT count(*) FROM events WHERE revision<=?", (prior[0],)).fetchone()[0]
                return 200, position
        if latest != revision:
            return 409, latest
        for event in events:
            if db.execute("SELECT 1 FROM events WHERE id=?", (event["id"],)).fetchone():
                db.rollback()
                return 409, latest
            if not allowed(db, event):
                db.rollback()
                return 422, latest
            payload = json.dumps(event, sort_keys=True, allow_nan=False)
            db.execute("INSERT INTO events(id,payload) VALUES (?,?)", (event["id"], payload))
        return 201, latest + len(events)


def allowed(db,event):
    kind = event["kind"]
    independent = {"goal","template","availability","variant","increment","weight"}
    if kind in independent:
        return True
    if kind == "start":
        previous = db.execute("""select json_extract(payload,'$.kind') from events
            where json_extract(payload,'$.kind') in ('start','finish') order by revision desc limit 1""").fetchone()
        return previous is None or previous[0]=="finish"
    rows = db.execute("select payload from events where json_extract(payload,'$.session')=? order by revision", (event["session"],))
    history = [json.loads(row[0]) for row in rows]
    if not any(e["kind"]=="start" for e in history):
        return False
    if kind in {"correct","undo"}:
        target = event["target"]
        exists = any(e["kind"]=="set" and e["id"]==target for e in history)
        if not exists or any(e["kind"]=="undo" and e["target"]==target for e in history):
            return False
    if kind=="correct":
        return True
    if any(e["kind"]=="finish" for e in history):
        return False
    paused = next((e["kind"]=="pause" for e in reversed(history) if e["kind"] in {"pause","resume"}),False)
    if kind=="resume":
        return paused
    return not (paused and kind in {"begin","set","pause"})


def valid(event):
    """Validate event fields used by the offline renderer and analytics."""
    kind = event["kind"]
    def number(key, minimum=0):
        value = event.get(key)
        return type(value) in (int, float) and math.isfinite(value) and value >= minimum

    def label(value):
        return isinstance(value, str) and 0 < len(value) <= 200

    if type(event["at"]) != int or event["at"] <= 0:
        return False
    if "plan" in event and not (isinstance(event["plan"],list) and len(event["plan"]) <= 100 and
            all(isinstance(row,list) and len(row)==2 and all(map(label,row)) for row in event["plan"])):
        return False
    if kind in {"duration", "start"}:
        if event["deadline"] is not None and type(event["deadline"]) != int:
            return False
        if kind == "duration":
            return event["mode"] in ("Minutes remaining", "Total minutes", "Unlimited")
        plan = event["plan"]
        return (event["id"] == event["session"] and label(event["routine"])
                and isinstance(plan, list) and 0 < len(plan) <= 100
                and all(isinstance(row, list) and len(row) == 2 and all(map(label, row)) for row in plan))
    if kind in {"template", "plan"}:
        if kind == "template" and not label(event.get("name")):
            return False
        if kind == "template" and event.get("archived") is True:
            return True
        plan = event["plan"]
        return (isinstance(plan, list) and len(plan) <= 100 and (kind == "plan" or bool(plan))
                and all(isinstance(row, list) and len(row) == 2 and all(map(label, row)) for row in plan))
    if kind in {"variant","set"}:
        for key in ("direct","indirect"):
            groups = event.get(key, [])
            if not isinstance(groups,list) or len(groups)>40 or not all(map(label,groups)):
                return False
        if kind=="variant":
            return label(event["name"]) and bool(event["direct"]) and label(event["convention"])
    if kind == "increment":
        return label(event["exercise"]) and number("load") and event["load"] > 0
    if kind == "pair":
        names = event["names"]
        return isinstance(names,list) and len(names) in (0,2) and all(map(label,names)) and len(set(names))==len(names)
    if kind == "advice":
        return isinstance(event["text"],str) and 0 < len(event["text"]) <= 6000
    if kind == "goal":
        return type(event["target"]) == int and 1 <= event["target"] <= 7
    if kind == "availability":
        windows = event["windows"]
        return isinstance(windows, list) and len(windows) <= 200 and all(
            type(w["at"]) == int and type(w["minutes"]) == int and 5 <= w["minutes"] <= 240 for w in windows)
    if kind == "correct":
        UUID(event["target"])
    if kind == "set" and (not isinstance(event.get("note", ""), str) or len(event.get("note", "")) > 240):
        return False
    if kind in {"set", "correct"}:
        return ((kind == "correct" or label(event["exercise"])) and number("load") and type(event["reps"]) == int
                and type(event.get("failed",False)) is bool and event.get("side","Both") in ("Both","Left","Right")
                and (event["reps"] > 0 or event["reps"] == 0 and event.get("failed")) and type(event["warm"]) == bool)
    if kind == "begin":
        return label(event["exercise"])
    if kind == "weight":
        return number("load") and event["load"] > 0
    if kind == "undo":
        UUID(event["target"])
        return True
    return kind in {"pause", "resume", "finish"}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def reply(self, status, value):
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/health":
            with closing(sqlite3.connect(DB)) as db, db:
                db.execute("select revision from events limit 1").fetchone()
            return self.reply(200,{"ok":True})
        if self.path in {"/api/reviews", "/api/nova/review", "/api/nova/goals", "/api/nova/attendance"}:
            if self.path.startswith("/api/nova"):
                token = os.getenv("GYM_NOVA_TOKEN")
                if not token or not hmac.compare_digest(self.headers.get("Authorization",""), "Bearer " + token):
                    return self.reply(403,{})
            with closing(sqlite3.connect(DB)) as db, db:
                if self.path == "/api/nova/attendance":
                    return self.reply(200, reviews.attendance(reviews.read_events(db)))
                if self.path == "/api/nova/goals":
                    return self.reply(200,reviews.goals(reviews.read_events(db),dt.datetime.now(reviews.ZONE)))
                reports = [json.loads(r[0]) for r in db.execute("select report from reviews order by period desc limit 52")]
            return self.reply(200, reports if self.path == "/api/reviews" else {"latest": next(iter(reports),None)})
        if self.path == "/api/events":
            with closing(sqlite3.connect(DB)) as db, db:
                events = [json.loads(row[0]) for row in db.execute("select payload from events order by revision")]
            self.reply(200, events)
        else:
            super().do_GET()

    def do_POST(self):
        if self.path not in {"/api/events", "/api/events/recover", "/api/coach"}:
            return self.reply(404, {})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {})
        try:
            size = int(self.headers["Content-Length"])
            limit = 2097152 if self.path == "/api/events/recover" else 32768
            if not 0 < size <= limit:
                return self.reply(413, {})
            body = json.loads(self.rfile.read(size))
            if self.path == "/api/coach":
                question = body.get("question")
                if not isinstance(question,str) or not 0 < len(question.strip()) <= 2000:
                    return self.reply(400,{})
                with closing(sqlite3.connect(DB)) as db, db:
                    facts = reviews.coach_facts(reviews.read_events(db),dt.datetime.now(reviews.ZONE))
                try:
                    if isinstance(body.get("session"),dict):
                        facts["active_session"] = body["session"]
                    return self.reply(200,reviews.coach(question,facts))
                except Exception:
                    return self.reply(503,{"error":"Coach unavailable. Your workout remains available."})
            events = body["events"] if self.path == "/api/events/recover" else [body["event"]]
            if type(body["revision"]) != int or body["revision"] < 0:
                raise ValueError()
            if not isinstance(events, list) or not 1 <= len(events) <= 2000:
                raise ValueError()
            for event in events:
                UUID(event["id"])
                UUID(event["session"])
                if not valid(event):
                    raise ValueError()
            status, revision = append_batch(events, body["revision"])
        except (ValueError, TypeError, KeyError, AttributeError):
            return self.reply(400, {})
        self.reply(status, {"revision": revision})


if __name__ == "__main__":
    initialize()
    reviews.run_scheduler(DB)
    ThreadingHTTPServer((os.getenv("GYM_BIND", "127.0.0.1"), int(os.getenv("GYM_PORT", "8015"))), Handler).serve_forever()
