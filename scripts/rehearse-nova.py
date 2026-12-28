"""Run from the assistant environment against an offline Phase 0 snapshot.
Never start a service. Only write to private, disposable copies.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/assistant"))
from app import automations, legacy, migrations, store

backup = runpy.run_path(str(Path(__file__).with_name("nova-backup.py")))


def check(condition, label):
    if not condition:
        raise ValueError("Rehearsal mismatch: " + label)


def rows(path, table):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute("SELECT * FROM " + table + " ORDER BY rowid").fetchall()


def rehearse(source, scratch):
    root = scratch / "input"
    output = scratch / "reverse"
    shutil.copytree(source, root)
    os.environ["NOVA_DATA_DIR"] = str(root)
    if migrations.marker().exists():
        backup["rehearse"](source, scratch / "rollback")
        for _ in range(2):
            migrations.apply()
            migrations.startup()
            migrations.verify()
        for name, tables in backup["DATABASES"].items():
            for table in (*tables, *backup["MIGRATED"].get(name, ())):
                check(rows(source / name, table) == rows(root / name, table), table)
        check(len(rows(root / "conversations.db", "thread_sessions")) ==
              len(rows(root / "conversations.db", "sessions")), "thread membership")
        backup["snapshot"](root, scratch / "saved")
        backup["rehearse"](scratch / "saved", scratch / "restored")
        os.environ["NOVA_DATA_DIR"] = str(scratch / "restored")
        migrations.startup()
        migrations.verify()
        print("Upgrade twice, retained histories, isolated rollback and upgraded restore verified")
        return
    print("Legacy inventory", legacy.inventory())
    rules, evidence = automations.read_file(), list(legacy.records())
    for _ in range(2):
        start = monotonic()
        migrations.apply()
        migrations.startup()
        migrations.verify()
        print("Apply and verify ms", round(1000 * (monotonic() - start)))
    for db, tables in backup["DATABASES"].items():
        for table in tables:
            before, after = rows(source / db, table), rows(root / db, table)
            if table == "approvals":
                with closing(store.connect(db, readonly=True)) as conn:
                    fields = [r[1] for r in conn.execute("PRAGMA table_info(approvals)")]
                for a, b in zip(before, after, strict=True):
                    expected = dict(zip(fields, a))
                    if expected["status"] == "pending":
                        expected.update(status="expired", resolved_via="migration")
                    check(dict(zip(fields, b)) == expected, table)
            else:
                check(before == after, table)
    check(len(rows(root / "conversations.db", "memory_evidence")) == len(evidence), "source links")
    for key, raw in rows(root / "conversations.db", "memory_evidence"):
        check(json.loads(raw) == next(r["source"] for r in evidence if r["id"] == key), "source")
    for kind, _, content, origin in rows(root / "conversations.db", "projection_revisions"):
        check((source / origin).read_text() == content, kind + " revision")
    legacy.export(output)
    for name in ("context/profile.md", "context/user-model.md"):
        check((source / name).read_bytes() == (output / name).read_bytes(), name)
    backup["snapshot"](root, scratch / "saved")
    backup["rehearse"](scratch / "saved", scratch / "restored")
    os.environ["NOVA_DATA_DIR"] = str(scratch / "restored")
    migrations.startup()
    migrations.verify()
    os.environ["NOVA_DATA_DIR"] = str(output)
    check(list(legacy.records()) == evidence, "observations")
    consumed = {r[0] for r in rows(root / "events.db", "consumed_automations")}
    check(automations.read_file() == {k:v for k,v in rules.items() if k not in consumed}, "rules")
    print("Restored release, legacy records, history, evidence and reverse export verified")


if __name__ == "__main__":
    os.umask(0o077)
    with TemporaryDirectory() as scratch:
        rehearse(Path(sys.argv[1]).resolve(strict=True), Path(scratch))
