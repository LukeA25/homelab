"""Transactional projections and evidence. Never hold a transaction over a model call."""
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime
import json
import time

from . import store

current = ContextVar("memory_transaction", default=None)


@contextmanager
def connection(write=False):
    if current.get() is not None:
        yield current.get()
        return
    with closing(store.connect("conversations.db")) as db, db:
        if write:
            db.execute("BEGIN IMMEDIATE")
        token = current.set(db)
        try:
            yield db
        finally:
            current.reset(token)


def revision(db, kind):
    row = db.execute("SELECT revision FROM projections WHERE kind=?", (kind,)).fetchone()
    return row[0] if row else 0


def projection(db, kind, text, origin):
    rev = revision(db, kind) + 1
    db.execute("INSERT OR REPLACE INTO projections VALUES(?,?,?)", (kind, text, rev))
    db.execute("INSERT INTO projection_revisions VALUES(?,?,?,?)", (kind, rev, text, origin))
    return rev


def read(kind):
    with connection() as db:
        return db.execute("SELECT content FROM projections WHERE kind=?", (kind,)).fetchone()[0].strip()


def put(db, record):
    key, source = record["id"], record["source"]
    when = datetime.fromisoformat(record["ts"]).timestamp()
    raw = json.dumps(record, sort_keys=True)
    db.execute("INSERT INTO memories VALUES(?,?,1)", (key, raw))
    db.execute("INSERT INTO memory_evidence VALUES(?,?)", (key, json.dumps(source)))
    db.execute("INSERT INTO memory_revisions VALUES(?,1,?)", (key, raw))
    for label in record.get("topics", []):
        db.execute("INSERT OR IGNORE INTO categories(label) VALUES(?)", (label,))
        db.execute("INSERT OR IGNORE INTO memory_categories SELECT ?,id FROM categories WHERE label=?", (key, label))
    if not db.execute("SELECT 1 FROM memory_fts WHERE ref=?", (key,)).fetchone():
        db.execute("INSERT INTO memory_fts VALUES(?,?,?,?)",
                   (record["text"] + " " + " ".join(record.get("topics", [])),
                    "observation:" + record["kind"], key, when))


def recent(limit):
    with connection() as db:
        records = db.execute("SELECT record FROM memories ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(row[0]) for row in reversed(records)]


def versions():
    with connection() as db:
        return dict(db.execute("SELECT kind,revision FROM projections"))


def finish(db, session, summary, changed):
    row = db.execute("""UPDATE sessions SET memory_status='done',summary=?,memory_error=NULL
        WHERE id=? AND memory_status='running' RETURNING ended_at""", (summary, session)).fetchone()
    if not row:
        raise ValueError("Memory claim lost")
    if summary:
        db.execute("INSERT INTO memory_fts VALUES(?,'summary',?,?)", (summary, session, row[0] or time.time()))
    db.execute("INSERT OR REPLACE INTO memory_outcomes VALUES(?,?)", (session, "updated" if changed else "unchanged"))
