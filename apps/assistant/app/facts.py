"""Versioned memory edits, evidence, taxonomy and erasure."""
from datetime import datetime, timezone
import hashlib
import json
import re
import time

from . import knowledge, last_turn, memory, sessions


def fingerprint(text):
    return hashlib.sha256(" ".join(text.casefold().split()).encode()).hexdigest()


def source(db, key, record):
    db.execute("INSERT OR IGNORE INTO memory_sources VALUES(?,?)", (key, json.dumps(record)))
    for topic in record.get("entities", [])[:8]:
        db.execute("INSERT OR IGNORE INTO memory_links VALUES(?,?,'entity')", (key, str(topic)[:80]))


def lookup(db, key):
    row = db.execute("SELECT * FROM memories WHERE id=?", (key,)).fetchone()
    if not row:
        raise LookupError("Memory unavailable")
    return json.loads(row["record"]) | {"revision": row["revision"]}


def view(db, key, device):
    record = lookup(db, key)
    record.pop("source", None)
    record["history"] = [{"ts": r["ts"], "text": r["text"], "kind": r["kind"]} for (raw,) in
        db.execute("SELECT record FROM memory_revisions WHERE memory_id=? ORDER BY revision", (key,))
        for r in [json.loads(raw)]]
    evidence = []
    for (raw,) in db.execute("SELECT source FROM memory_sources WHERE memory=?", (key,)):
        item = json.loads(raw)
        sid = item.get("session")
        owner = db.execute("SELECT device_id FROM sessions WHERE id=?", (sid,)).fetchone()
        visible = (owner[0] if owner else item.get("device")) == device.id
        evidence.append({k: v for k, v in item.items() if k in ("type", "date", "valid_from", "valid_to") or
                         (visible and k in ("session", "evidence", "turns"))})
    record["evidence"] = evidence
    record["links"] = [dict(r) for r in db.execute("SELECT related,relation FROM memory_links WHERE memory=?", (key,))]
    return record


def search(device, query="", limit=40):
    with knowledge.connection() as db:
        q = sessions._fts_query(query)
        if q:
            ids = db.execute("""SELECT DISTINCT ref FROM memory_fts WHERE memory_fts MATCH ?
                AND ref IN (SELECT id FROM memories) ORDER BY rank LIMIT ?""", (q, limit))
        elif query.strip():
            return []
        else:
            ids = db.execute("SELECT id FROM memories ORDER BY rowid DESC LIMIT ?", (limit,))
        return [view(db, key, device) for (key,) in ids]


def update(db, record):
    key = record["id"]
    rev = record.pop("revision") + 1
    raw = json.dumps(record)
    db.execute("UPDATE memories SET record=?,revision=? WHERE id=?", (raw, rev, key))
    db.execute("INSERT INTO memory_revisions VALUES(?,?,?)", (key, rev, raw))
    db.execute("DELETE FROM memory_categories WHERE memory_id=?", (key,))
    for label in record["topics"]:
        db.execute("INSERT OR IGNORE INTO categories(label) VALUES(?)", (label,))
        db.execute("INSERT INTO memory_categories SELECT ?,id FROM categories WHERE label=?", (key, label))
    db.execute("DELETE FROM embeddings WHERE memory=?", (key,))
    db.execute("DELETE FROM memory_fts WHERE ref=?", (key,))
    history = [json.loads(r[0])["text"] for r in db.execute(
        "SELECT record FROM memory_revisions WHERE memory_id=? AND revision<?", (key,rev))]
    if history:
        db.execute("INSERT INTO memory_fts VALUES(?,?,?,?)", (" ".join(dict.fromkeys(history)),
                   "observation:history", key, time.time()))
    db.execute("INSERT INTO memory_fts VALUES(?,?,?,?)", (record["text"]+" "+" ".join(record["topics"]),
               "observation:"+record["kind"], key, datetime.fromisoformat(record["ts"]).timestamp()))


def classify(db, changes):
    """Bounded per-memory reassignments implement split, merge and rename."""
    if len(changes) > 20:
        raise ValueError("Category batch too large")
    for change in changes:
        item = lookup(db, change["id"])
        if item["revision"] != change["revision"]:
            raise ValueError("Stale classification")
        labels = list(dict.fromkeys(t.strip().casefold() for t in change["topics"] if t.strip()))
        if not labels or len(labels) > 8 or any(len(t) > 40 for t in labels):
            raise ValueError("Invalid category")
        if labels != item["topics"]:
            db.execute("INSERT INTO category_history(ts,operation) VALUES(?,?)",
                       (time.time(), json.dumps({"from": item["topics"], **change})))
            update(db, item | {"topics": labels})


def regenerate(db):
    lines = [f"- {r['ts'][:10]} ({r['kind']}) {r['text']}" for r in reversed(knowledge.recent(20))]
    knowledge.projection(db, "user_model", "# User model\n\n## Summary\n"+"\n".join(lines)[:1800], "facts")


def correct(key, revision, text, device):
    text = " ".join(text.split())
    if not text or len(text) > 1000:
        raise ValueError("Invalid correction")
    with knowledge.connection(write=True) as db:
        item = lookup(db, key)
        if revision != item["revision"]:
            raise ValueError("Reload changed memory")
        evidence = {"type": "correction", "device": device.id, "date": time.time()}
        source(db, key, evidence)
        update(db, item | dict(text=text, kind="statement", ts=datetime.now(timezone.utc).isoformat(),
                               source=evidence, supersedes=revision))
        regenerate(db)
        return view(db, key, device)


def forget(key, revision, receipt=None):
    with knowledge.connection(write=True) as db:
        if receipt:
            if not db.execute("INSERT OR IGNORE INTO forgotten VALUES(?)", ("approval:"+receipt,)).rowcount:
                return {"ok":True}
        if lookup(db, key)["revision"] != revision:
            raise ValueError("Reload changed memory")
        phrases = {json.loads(r[0])["text"] for r in db.execute(
            "SELECT record FROM memory_revisions WHERE memory_id=?", (key,))}
        origins = [json.loads(r[0]) for r in db.execute("SELECT source FROM memory_sources WHERE memory=?", (key,))]
        affected = {s["session"] for s in origins if s.get("session")}
        phrases.update(s["evidence"] for s in origins if s.get("evidence"))
        # Remove exact evidence spans while preserving unrelated parts of a long turn.
        for phrase in phrases:
            db.execute("INSERT OR IGNORE INTO forgotten VALUES(?)", (fingerprint(phrase),))
        pattern = re.compile("|".join(re.escape(p) if len(p.strip()) >= 4 else "^"+re.escape(p)+"$"
                                      for p in sorted(phrases,key=len,reverse=True) if p), re.I)
        for tid, sid, text in db.execute("SELECT id,session_id,text FROM turns"):
            cleaned = pattern.sub("[removed]", text)
            if cleaned != text:
                affected.add(sid)
                db.execute("UPDATE turns SET text=? WHERE id=?", (cleaned,tid))
        affected.update(r[0] for r in db.execute("SELECT id,summary FROM sessions WHERE summary IS NOT NULL")
                        if pattern.search(r[1]))
        for sid in affected:
            db.execute("UPDATE sessions SET summary=NULL,memory_status='skipped' WHERE id=? AND ended_at IS NOT NULL", (sid,))
            db.execute("DELETE FROM session_summaries WHERE session=?", (sid,))
            db.execute("DELETE FROM memory_fts WHERE ref=?", (sid,))
            db.execute("""INSERT INTO memory_fts SELECT text,'turn:'||role,session_id,ts FROM turns
                WHERE session_id=? AND role IN ('assistant','user') AND text!='[removed]'""", (sid,))
            db.execute("UPDATE import_progress SET state='forgotten' WHERE session=?", (sid,))
        for table in ("memory_categories", "memory_evidence", "memory_revisions"):
            db.execute(f"DELETE FROM {table} WHERE memory_id=?", (key,))
        db.execute("DELETE FROM memory_sources WHERE memory=?", (key,))
        db.execute("DELETE FROM memory_links WHERE memory=? OR related=?", (key, key))
        db.execute("DELETE FROM embeddings WHERE memory=?", (key,))
        db.execute("DELETE FROM memory_fts WHERE ref=?", (key,))
        db.execute("DELETE FROM category_history WHERE json_extract(operation,'$.id')=?", (key,))
        db.execute("DELETE FROM memories WHERE id=?", (key,))

        # Retain provenance for unrelated revisions. Redact only matching lines.
        for rev, old in db.execute("SELECT revision,content FROM projection_revisions WHERE kind='user_model'").fetchall():
            cleaned = "\n".join(line for line in old.splitlines() if not any(
                phrase.casefold() in line.casefold() for phrase in phrases if phrase))
            if cleaned != old:
                db.execute("UPDATE projection_revisions SET content=? WHERE kind='user_model' AND revision=?",
                           (cleaned, rev))
        regenerate(db)
    memory.clear_all()
    last_turn.set_result({})
    return {"ok": True}
