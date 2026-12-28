"""Snapshot Nova state and rehearse recovery without starting a service.

A live backup is consistent per database. Quiesce all writers for an approved
migration checkpoint. Omit --output for a temporary rehearsal only.
"""
import argparse
from contextlib import closing
import filecmp
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

DATABASES = {
    "auth/devices.db": ("devices",),
    "nova.db": ("approvals",),
    "conversations.db": ("sessions", "turns", "memory_fts"),
    "events.db": ("events", "notifications", "personal_reminders", "planner_runs"),
}
MIGRATED = {
    "nova.db": ("jobs", "job_events", "job_history", "interactions", "request_receipts", "approval_bindings"),
    "conversations.db": ("memories", "memory_evidence", "projections", "projection_revisions"),
    "events.db": ("automation_rules", "automation_revisions", "event_signals"),
}
FILES = ("nova-config.yaml", "automations.md", "context/persona.md",
         "context/profile.md", "context/user-model.md", "history/observations.jsonl")


def reader(path):
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True))


def validate(path, required):
    with reader(path) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite foreign key check failed")
        names = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if not names.issuperset(required):
            raise ValueError("Required tables missing")
        return {name: db.execute('SELECT count(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0]
                for name in names}


def snapshot(source, target, *, databases_only=False):
    target.mkdir(mode=0o700)
    (target / "auth").mkdir()
    for name in DATABASES:
        with reader(source / name) as live, closing(sqlite3.connect(target / name)) as saved:
            live.backup(saved, pages=128)
            saved.execute("PRAGMA journal_mode=DELETE")
    if databases_only:
        return
    for name in ("context", "history", "logs"):
        shutil.copytree(source / name, target / name, ignore=shutil.ignore_patterns("*.lock"))
    marker = source / "nova-release.json"
    if marker.exists():
        if json.loads(marker.read_text()) not in [{"state": "active", "version": v} for v in (1, 2, 3, 4, 5, 6, 7)]:
            raise ValueError("Incomplete or unsupported cutover")
        shutil.copyfile(marker, target / marker.name)
    if (source / "calendar/direct.json").is_file():
        (target / "calendar").mkdir()
        shutil.copyfile(source / "calendar/direct.json",target / "calendar/direct.json")
    for name in FILES[:2]:
        if (source / name).exists():
            shutil.copyfile(source / name, target / name)
    required = ("context/persona.md", "nova-config.yaml") if marker.exists() else FILES
    for name in required:
        if not (target / name).is_file():
            raise ValueError("Required state file missing")


def rehearse(saved, restored):
    shutil.copytree(saved, restored)
    files = [p.relative_to(saved) for p in saved.rglob("*") if p.is_file()]
    if not all(filecmp.cmp(saved / p, restored / p, shallow=False) for p in files):
        raise ValueError("Restore differs from snapshot")
    for name, required in DATABASES.items():
        if (saved / "nova-release.json").exists() and name in MIGRATED:
            required += ("schema_migrations", *MIGRATED[name])
            version = json.loads((saved / "nova-release.json").read_text())["version"]
            if version >= 2 and name == "events.db":
                required += ("push_primary", "reminder_cards")
            if version >= 7 and name == "events.db":
                required += ("pass_decisions",)
            if version >= 7 and name == "conversations.db":
                required += ("artifacts", "artifact_revisions", "artifact_requests")
            if version >= 6 and name == "nova.db":
                required += ("voice_work", "voice_steps")
            if version >= 5 and name == "nova.db":
                required += ("action_drafts",)
            if version >= 5 and name == "events.db":
                required += ("action_history", "calendar_parts", "calendar_batches")
            if version >= 4 and name == "events.db":
                required += ("planning_imports", "goals", "goal_versions", "goal_pauses", "activities", "activity_goals",
                             "activity_corrections", "tasks", "reminder_links", "planning_receipts",
                             "commitments", "calendar_sync", "calendar_operations", "wake_rules", "wake_overrides")
            if version >= 3 and name == "conversations.db":
                required += ("threads", "thread_sessions", "chat_requests", "model_usage", "session_summaries")
        counts = validate(saved / name, required)
        if counts != validate(restored / name, required):
            raise ValueError("Restored row counts differ")
        print(name, {table: counts[table] for table in required})
    print(f"Verified {len(files)} files and all restored table counts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--databases-only", action="store_true",
                        help="Exclude settings, context, history, logs and automation rules")
    parser.add_argument("--output", type=Path, help="New private directory outside the checkout and source")
    args = parser.parse_args()
    os.umask(0o077)
    source = args.source.resolve(strict=True)
    output = args.output.resolve() if args.output else None
    if output:
        # Worktrees use a .git file. An empty .git mount can also exist on /tmp.
        if output.exists() or output.is_relative_to(source) or any(
                (p / ".git").is_file() or (p / ".git/HEAD").is_file() for p in output.parents):
            parser.error("Use a new path outside the data tree and repository")
    with tempfile.TemporaryDirectory(dir=output.parent if output else None) as work:
        saved = Path(work) / "backup"
        snapshot(source, saved, databases_only=args.databases_only)
        rehearse(saved, Path(work) / "restored")
        if output:
            saved.rename(output)
        else:
            print("Rehearsal only. No retained backup.")


if __name__ == "__main__":
    main()
