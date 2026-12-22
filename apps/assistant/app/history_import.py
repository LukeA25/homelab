"""Local ChatGPT conversations.json preview and explicitly authorized staged import."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time

from . import devices, facts, knowledge, migrations, routing

SECRET = re.compile(r"(?i)(password|api[ _-]?key|secret|authorization|bearer|access[ _-]?token|sk-[\w-]{12}|\b\d{13,19}\b)")
MAX_RECORD = 16 * 1024 * 1024


def records(file):
    """Stream a JSON array with bounded memory and reject truncated input."""
    decoder = json.JSONDecoder()
    buf = ""
    first = True
    started = False
    while True:
        chunk = file.read(65536)
        buf = (buf + chunk).lstrip()
        if len(buf) > MAX_RECORD:
            raise ValueError("Conversation exceeds import size limit")
        if not started and buf:
            if not buf.startswith("["):
                raise ValueError("Expected a JSON array")
            buf = buf[1:].lstrip()
            started = True
        while started and buf:
            if buf.startswith("]"):
                if buf[1:].strip() or any(line.strip() for line in file):
                    raise ValueError("Unexpected data after export")
                return
            pending = buf
            if not first:
                if not pending.startswith(","):
                    raise ValueError("Invalid array separator")
                pending = pending[1:].lstrip()
            try:
                item, end = decoder.raw_decode(pending)
            except json.JSONDecodeError:
                break
            yield item
            first = False
            buf = pending[end:].lstrip()
        if not chunk:
            raise ValueError("Incomplete export")


def parse(item):
    identity = item.get("conversation_id") or item["id"]
    if not isinstance(identity, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,128}", identity):
        raise ValueError("Invalid identity")
    node = item["current_node"]
    seen = set()
    turns = []
    while node:
        if node in seen:
            raise ValueError("Cyclic branch")
        seen.add(node)
        data = item["mapping"][node]
        msg = data.get("message")
        if msg and msg["author"]["role"] in ("user", "assistant"):
            role = msg["author"]["role"]
            ts = float(msg.get("create_time") or item["create_time"])
            if not math.isfinite(ts) or not 0 < ts <= time.time()+86400:
                raise ValueError("Invalid timestamp")
            text = "\n".join(p for p in msg["content"].get("parts", []) if isinstance(p,str)).strip()
            if text and not SECRET.search(text):
                turns.append((node, role, ts, text))
        node = data.get("parent")
    turns.reverse()
    if not any(t[1] == "user" for t in turns):
        raise ValueError("No eligible user content")
    return identity, turns


def stage(identity, turns, device):
    digest = hashlib.sha256(json.dumps(turns).encode()).hexdigest()
    sid = "import_" + hashlib.sha256((identity+digest).encode()).hexdigest()
    with knowledge.connection(write=True) as db:
        old = db.execute("SELECT digest,state FROM import_progress WHERE source=?", (identity,)).fetchone()
        if old and (old["digest"] == digest or old["state"] == "forgotten"):
            return "duplicate"
        if old:
            return "changed_review"
        for _, _, _, text in turns:
            if db.execute("SELECT 1 FROM forgotten WHERE digest=?", (facts.fingerprint(text),)).fetchone():
                return "excluded"
        start, end = turns[0][2], turns[-1][2]
        db.execute("""INSERT INTO sessions(id,device_id,mode,started_at,last_activity,ended_at,memory_status,memory_next_at)
            VALUES(?,?,'import',?,?,?,'pending',?)""", (sid,device.id,start,end,end,time.time()))
        db.execute("INSERT INTO threads VALUES(?,?,?,NULL)", ("th_"+sid,device.id,end))
        db.execute("INSERT INTO thread_sessions VALUES(?,?)", (sid,"th_"+sid))
        for node, role, ts, text in turns:
            cur = db.execute("INSERT INTO turns(session_id,ts,role,text) VALUES(?,?,?,?)", (sid,ts,role,text))
            db.execute("INSERT INTO imported_turns VALUES(?,?,?)", (cur.lastrowid,identity,node))
            db.execute("INSERT INTO memory_fts VALUES(?,?,?,?)", (text,"turn:"+role,sid,ts))
        db.execute("INSERT INTO import_progress VALUES(?,?,'queued',?,?)", (identity,digest,sid,time.time()))
        return "queued"


def run(file, *, device=None, exclude=(), batch=10):
    counts = dict(rejected=0, excluded=0, preview=0, queued=0, duplicate=0, changed_review=0)
    estimate = 0.
    inp, out = routing.prices(False)
    for item in records(file):
        try:
            identity, turns = parse(item)
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            counts["rejected"] += 1
            continue
        if identity in exclude:
            counts["excluded"] += 1
            continue
        outcome = stage(identity, turns, device) if device else "preview"
        counts[outcome] += 1
        if outcome in ("queued","preview"):
            chars = sum(len(t[3]) for t in turns if t[1] == "user")
            estimate += ((chars/3 + 4000)*inp + 4096*out)*math.ceil(max(1,chars)/30000)/1e6
        if device and counts["queued"] >= batch:
            break
    return dict(counts, estimated_usd=round(estimate,5))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--batch", type=int, choices=range(1,51), default=10)
    parser.add_argument("--authorize-hosted-extraction", metavar="DEVICE_ID")
    args = parser.parse_args()
    path = args.export.resolve(strict=True)
    if any((p/".git").exists() for p in path.parents):
        parser.error("Keep the export outside Git")
    os.umask(0o077)
    device = None
    if args.authorize_hosted_extraction:
        migrations.startup()
        if not migrations.active():
            parser.error("Requires schema 3")
        device = devices.get_active(args.authorize_hosted_extraction)
        if not device or not device.allows("nova.memory"):
            parser.error("Select an authorized personal device")
        with path.open() as file:
            run(file, exclude=args.exclude)
    with path.open() as file:
        print(json.dumps(run(file, device=device, exclude=args.exclude, batch=args.batch)))


if __name__ == "__main__":
    main()
