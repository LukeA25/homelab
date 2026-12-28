"""Offline, additive migrations. Run only with all writers stopped."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import time

from . import store, schema3, schema4, schema5, schema6, schema7

MARKER = "nova-release.json"
VERSION = 7
SCHEMA = {
    "nova.db": """
CREATE TABLE IF NOT EXISTS approval_bindings(id TEXT PRIMARY KEY, digest TEXT NOT NULL);
CREATE TABLE jobs(id TEXT PRIMARY KEY, device TEXT NOT NULL, scope TEXT NOT NULL,
 kind TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL,
 created REAL NOT NULL, updated REAL NOT NULL, reason TEXT, progress INTEGER,
 resource INTEGER NOT NULL, attempt INTEGER DEFAULT 0, lease REAL, source TEXT,
 session TEXT, correlation TEXT, result_ref TEXT, cancelable INTEGER NOT NULL);
CREATE INDEX job_owner ON jobs(device, updated);
CREATE TABLE job_events(seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT REFERENCES jobs(id),
 device TEXT NOT NULL, scope TEXT NOT NULL, snapshot TEXT NOT NULL);
CREATE TABLE job_history(job_id TEXT REFERENCES jobs(id), revision INTEGER, status TEXT NOT NULL,
 updated REAL NOT NULL, attempt INTEGER, PRIMARY KEY(job_id,revision));
CREATE TABLE interactions(id TEXT PRIMARY KEY, job_id TEXT REFERENCES jobs(id), expires REAL NOT NULL);
CREATE TABLE request_receipts(device TEXT, key TEXT, digest TEXT NOT NULL, response TEXT,
 created REAL NOT NULL, PRIMARY KEY(device,key));
CREATE TABLE service_heartbeats(service TEXT PRIMARY KEY, revision TEXT, protocol INTEGER, updated REAL);
""",
    "conversations.db": """
CREATE TABLE memories(id TEXT PRIMARY KEY, record TEXT NOT NULL, revision INTEGER NOT NULL);
CREATE TABLE memory_evidence(memory_id TEXT PRIMARY KEY REFERENCES memories(id), source TEXT NOT NULL);
CREATE TABLE memory_revisions(memory_id TEXT REFERENCES memories(id), revision INTEGER, record TEXT,
 PRIMARY KEY(memory_id,revision));
CREATE TABLE categories(id INTEGER PRIMARY KEY, label TEXT UNIQUE);
CREATE TABLE memory_categories(memory_id TEXT REFERENCES memories(id), category INTEGER REFERENCES categories(id),
 PRIMARY KEY(memory_id,category));
CREATE TABLE projections(kind TEXT PRIMARY KEY, content TEXT NOT NULL, revision INTEGER NOT NULL);
CREATE TABLE projection_revisions(kind TEXT, revision INTEGER, content TEXT, origin TEXT, PRIMARY KEY(kind,revision));
CREATE TABLE import_records(source TEXT PRIMARY KEY, digest TEXT NOT NULL);
CREATE TABLE memory_outcomes(session_id TEXT PRIMARY KEY, outcome TEXT NOT NULL);
""",
    "events.db": """
CREATE TABLE automation_rules(id TEXT PRIMARY KEY, record TEXT, revision INTEGER NOT NULL, state TEXT NOT NULL);
CREATE TABLE automation_revisions(id TEXT, revision INTEGER, record TEXT, state TEXT, changed REAL,
 PRIMARY KEY(id,revision));
CREATE TABLE automation_sources(id TEXT PRIMARY KEY, digest TEXT NOT NULL);
CREATE TABLE event_signals(source TEXT, occurrence TEXT, observed REAL, received REAL, payload TEXT,
 PRIMARY KEY(source,occurrence));
"""}


PUSH_SQL = """CREATE TABLE IF NOT EXISTS push_primary (
        id INTEGER PRIMARY KEY CHECK(id=1), device TEXT NOT NULL, fingerprint TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reminder_cards(
 id TEXT PRIMARY KEY, event TEXT UNIQUE NOT NULL, device TEXT NOT NULL, expires REAL NOT NULL,
 decision TEXT, answered REAL)"""


def push_schema(db):
    for statement in PUSH_SQL.split(";"):
        db.execute(statement)


def checksum(sql):
    return sha256(sql.encode()).hexdigest()


def marker():
    return store.data_dir() / MARKER


def active():
    if not marker().exists():
        return False
    if json.loads(marker().read_text()) != {"version": VERSION, "state": "active"}:
        raise RuntimeError("Incomplete or unsupported NOVA release")
    return True


def history(db, sql, *, before_planning=False, upgrading=False):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='schema_migrations'").fetchone():
        return False
    records = [tuple(r) for r in db.execute("SELECT version,digest FROM schema_migrations ORDER BY version")]
    expected = [(1, checksum(sql))]
    if sql == SCHEMA["events.db"]:
        expected.append((2, checksum(PUSH_SQL)))
        if not before_planning:
            expected.append((4, checksum(schema4.SQL)))
    if sql == SCHEMA["conversations.db"]:
        expected.append((3, checksum(schema3.SQL)))
    for name, extra in schema5.SQL.items():
        if sql == SCHEMA[name] and (not upgrading or any(v == 5 for v, _ in records)):
            expected.append((5, checksum(extra)))
    if sql == SCHEMA["nova.db"] and (not upgrading or any(v == 6 for v, _ in records)):
        expected.append((6, checksum(schema6.SQL)))
    for name, extra in schema7.SQL.items():
        if sql == SCHEMA[name] and (not upgrading or any(v == 7 for v, _ in records)):
            expected.append((7, checksum(extra)))
    if records != expected:
        raise RuntimeError("Incompatible schema history")
    return True


def verify(full=True):
    for name, sql in SCHEMA.items():
        with closing(store.connect(name, readonly=True)) as db:
            if name == "events.db" and [r[1] for r in db.execute("PRAGMA table_info(push_primary)")] != ["id", "device", "fingerprint"]:
                raise RuntimeError("Invalid push selection schema")
            if not history(db, sql):
                raise RuntimeError("Migration missing")
            extra = {"events.db": PUSH_SQL + ";" + schema4.SQL, "conversations.db": schema3.SQL}
            for statement in (sql + ";" + extra.get(name, "") + ";" + schema5.SQL.get(name, "") + ";" + (schema6.SQL if name == "nova.db" else "") + ";" + schema7.SQL.get(name, "")).split(";"):
                if statement.strip().startswith("CREATE TABLE"):
                    table = statement.split("(")[0].split()[-1]
                    if not db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
                        raise RuntimeError("Table missing: " + table)
            if full and (db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                         or db.execute("PRAGMA foreign_key_check").fetchone()):
                raise RuntimeError("Database integrity failed")


def startup():
    if active():
        verify(full=False)
    elif any((store.data_dir() / n).exists() and migrated(n) for n in SCHEMA):
        raise RuntimeError("Missing cutover marker")


def migrated(name, upgrading=False):
    with closing(store.connect(name, readonly=True)) as db:
        return history(db, SCHEMA[name], upgrading=upgrading)


def source_digest():
    from . import context_files, observations, automations
    root = store.data_dir()
    paths = [root / context_files.FILES[kind]["path"] for kind in ("profile", "user_model")]
    paths += [root / observations.PATH, root / automations.PATH]
    paths += sorted(root.glob("history/context-versions/*/*.md"))
    return checksum(json.dumps([(str(p.relative_to(root)), sha256(p.read_bytes()).hexdigest()
                                 if p.exists() else None) for p in paths]))


def upgrade_threads(db):
    for statement in schema3.SQL.split(";"):
        if statement.strip():
            db.execute(statement)
    db.execute("INSERT INTO schema_migrations VALUES(3,?,?)", (checksum(schema3.SQL), time.time()))


def upgrade_planning(db):
    for statement in schema4.SQL.split(";"):
        if statement.strip():
            db.execute(statement)
    db.execute("INSERT INTO schema_migrations VALUES(4,?,?)", (checksum(schema4.SQL), time.time()))


def upgrade_actions(db, name):
    if name not in schema5.SQL or db.execute(
        "SELECT 1 FROM schema_migrations WHERE version=5"
    ).fetchone():
        return
    for statement in schema5.SQL[name].split(";"):
        if statement.strip():
            db.execute(statement)
    db.execute("INSERT INTO schema_migrations VALUES(5,?,?)", (checksum(schema5.SQL[name]), time.time()))


def upgrade_voice(db):
    if db.execute("SELECT 1 FROM schema_migrations WHERE version=6").fetchone():
        return
    for statement in schema6.SQL.split(";"):
        if statement.strip():
            db.execute(statement)
    db.execute("INSERT INTO schema_migrations VALUES(6,?,?)", (checksum(schema6.SQL), time.time()))


def upgrade_passes(db, name):
    if name not in schema7.SQL or db.execute("SELECT 1 FROM schema_migrations WHERE version=7").fetchone():
        return
    for statement in schema7.SQL[name].split(";"):
        if statement.strip():
            db.execute(statement)
    db.execute("INSERT INTO schema_migrations VALUES(7,?,?)", (checksum(schema7.SQL[name]), time.time()))


def apply():
    from . import approvals, sessions, automations
    with store.file_lock(marker()):
        if marker().exists():
            state = json.loads(marker().read_text())
            if state in ({"version": 1, "state": "active"}, {"version": 2, "state": "upgrading"}):
                # No legacy re-import. Preserve the Phase 1 checksums and active rules.
                for name, sql in SCHEMA.items():
                    with closing(store.connect(name, readonly=True)) as db:
                        rows = [tuple(r) for r in db.execute("SELECT version,digest FROM schema_migrations ORDER BY version")]
                        if rows != [(1, checksum(sql))]:
                            history(db, sql, before_planning=True, upgrading=True)
                store.atomic_write(marker(), json.dumps({"version": 2, "state": "upgrading"}))
                with closing(store.connect("events.db")) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    push_schema(db)
                    db.execute("INSERT OR IGNORE INTO schema_migrations VALUES(2,?,?)", (checksum(PUSH_SQL), time.time()))
                state = {"version": 2, "state": "active"}
                store.atomic_write(marker(), json.dumps(state))
            if state in ({"version": 2, "state": "active"}, {"version": 3, "state": "upgrading"}):
                for name in ("nova.db", "events.db"):
                    with closing(store.connect(name, readonly=True)) as db:
                        if not history(db, SCHEMA[name], before_planning=True, upgrading=True):
                            raise RuntimeError("Missing schema")
                with closing(store.connect("conversations.db")) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    rows = [tuple(r) for r in db.execute("SELECT version,digest FROM schema_migrations ORDER BY version")]
                    pending = rows == [(1, checksum(SCHEMA["conversations.db"]))]
                    if not pending:
                        history(db, SCHEMA["conversations.db"], upgrading=True)
                    store.atomic_write(marker(), json.dumps({"version": 3, "state": "upgrading"}))
                    if pending:
                        upgrade_threads(db)
                state = {"version": 3, "state": "active"}
                store.atomic_write(marker(), json.dumps(state))
            if state in ({"version": 3, "state": "active"}, {"version": 4, "state": "upgrading"}):
                for name in ("nova.db", "conversations.db"):
                    if not migrated(name, upgrading=True):
                        raise RuntimeError("Missing schema")
                with closing(store.connect("events.db")) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    done = db.execute("SELECT 1 FROM schema_migrations WHERE version=4").fetchone()
                    if not history(db, SCHEMA["events.db"], before_planning=not done, upgrading=True):
                        raise RuntimeError("Missing events schema")
                    store.atomic_write(marker(), json.dumps({"version": 4, "state": "upgrading"}))
                    if not done:
                        upgrade_planning(db)
                state = {"version": 4, "state": "active"}
            if state in ({"version": 4, "state": "active"}, {"version": 5, "state": "upgrading"}):
                store.atomic_write(marker(), json.dumps({"version": 5, "state": "upgrading"}))
                for name in schema5.SQL:
                    with closing(store.connect(name)) as db, db:
                        db.execute("BEGIN IMMEDIATE")
                        if not history(db, SCHEMA[name], upgrading=True):
                            raise RuntimeError("Missing schema")
                        upgrade_actions(db, name)
                state = {"version": 5, "state": "active"}
            if state in ({"version": 5, "state": "active"}, {"version": 6, "state": "upgrading"}):
                store.atomic_write(marker(), json.dumps({"version": 6, "state": "upgrading"}))
                with closing(store.connect("nova.db")) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    if not history(db, SCHEMA["nova.db"], upgrading=True):
                        raise RuntimeError("Missing schema")
                    upgrade_voice(db)
                state = {"version": 6, "state": "active"}
            if state in ({"version": 6, "state": "active"}, {"version": 7, "state": "upgrading"}):
                store.atomic_write(marker(), json.dumps({"version": 7, "state": "upgrading"}))
                for name in schema7.SQL:
                    with closing(store.connect(name)) as db, db:
                        db.execute("BEGIN IMMEDIATE")
                        if not history(db, SCHEMA[name], upgrading=True):
                            raise RuntimeError("Missing schema")
                        upgrade_passes(db, name)
                verify()
                store.atomic_write(marker(), json.dumps({"version": VERSION, "state": "active"}))
                return
            if state.get("state") != "migrating":
                startup()
                verify()
                return
            if state != {"version": VERSION, "state": "migrating", "source": source_digest()}:
                raise RuntimeError("Migration inputs changed. Restore the checkpoint")
        else:
            startup()
            state = {"version": VERSION, "state": "migrating", "source": source_digest()}
            store.atomic_write(marker(), json.dumps(state))
        # Reuse v1 bootstrap SQL, including on an empty data directory.
        approvals._conn().close()
        sessions._conn().close()
        with automations.connection():
            pass
        for name, sql in SCHEMA.items():
            with closing(store.connect(name)) as db, db:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE")
                if history(db, sql):
                    continue
                db.execute("CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY,digest TEXT,applied REAL)")
                for statement in sql.split(";"):
                    if statement.strip():
                        db.execute(statement)
                if name == "nova.db":
                    db.execute("UPDATE approvals SET status='expired',resolved_via='migration' WHERE status='pending'")
                elif name in ("events.db", "conversations.db"):
                    from . import legacy
                    legacy.import_into(name, db)
                db.execute("INSERT INTO schema_migrations VALUES (?,?,?)", (1, checksum(sql), time.time()))
                if name == "conversations.db":
                    upgrade_threads(db)
                if name == "events.db":
                    push_schema(db)
                    db.execute("INSERT INTO schema_migrations VALUES(2,?,?)", (checksum(PUSH_SQL), time.time()))
                    upgrade_planning(db)
                upgrade_actions(db, name)
                if name == "nova.db":
                    upgrade_voice(db)
                upgrade_passes(db, name)
        verify()
        if state["source"] != source_digest():
            raise RuntimeError("Migration inputs changed. Restore the checkpoint")
        store.atomic_write(marker(), json.dumps({"version": VERSION, "state": "active"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inspect", "plan", "apply", "verify", "export-legacy"])
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--target", type=int, choices=[VERSION], default=VERSION)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    root = args.data_dir.resolve(strict=True)
    if not root.is_dir() or any((p / ".git/HEAD").is_file() or (p / ".git").is_file()
                                for p in (root, *root.parents)):
        parser.error("use a data directory outside the checkout")
    os.environ["NOVA_DATA_DIR"] = str(root)
    if args.command == "apply":
        apply()
    elif args.command == "verify":
        startup()
        verify()
    elif args.command == "export-legacy":
        from . import legacy
        if not args.output or args.output.resolve().is_relative_to(root):
            parser.error("use a new output outside the source")
        startup()
        verify()
        legacy.export(args.output.resolve())
    else:
        from . import legacy
        print(json.dumps(legacy.inventory()))
        for name in SCHEMA:
            if name == "conversations.db" and marker().exists() and json.loads(marker().read_text()).get("version", 0) < 3:
                print(name, "pending version 3 threads")
            elif name == "events.db" and marker().exists() and json.loads(marker().read_text()).get("version") == 1:
                print(name, "pending version 2 push selection")
            else:
                print(name, "current" if (root / name).exists() and migrated(name) else "pending")
        return
    print(args.command, "verified schema", VERSION)


if __name__ == "__main__":
    main()
