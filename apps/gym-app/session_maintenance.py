"""One-off journal maintenance: inspect or merge duplicate same-day workout sessions."""
from __future__ import annotations

import json
import os
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import backup
import reviews
import sqlite3

ZONE = ZoneInfo(os.getenv("DISPLAY_TZ", "America/Chicago"))
LOG_PREFIX = "GYM_MAINTENANCE"


def _log(payload: dict) -> None:
    print(f"{LOG_PREFIX}_JSON={json.dumps(payload, sort_keys=True)}", flush=True)


def _session_sets(events: list[dict], session_id: str) -> list[dict]:
    undone = {e["target"] for e in events if e["kind"] == "undo" and e["session"] == session_id}
    corrections = {
        e["target"]: e for e in events if e["kind"] == "correct" and e["session"] == session_id
    }
    rows = []
    for e in events:
        if e["kind"] != "set" or e["session"] != session_id or e["id"] in undone:
            continue
        change = corrections.get(e["id"])
        rows.append({**e, **({k: change[k] for k in ("load", "reps", "warm", "failed", "side") if k in change})} if change else e)
    return rows


def finished_sessions(events: list[dict], *, zone: ZoneInfo = ZONE) -> list[dict]:
    by_session: dict[str, list[dict]] = {}
    for e in events:
        sid = e.get("session")
        if isinstance(sid, str):
            by_session.setdefault(sid, []).append(e)
    sessions = []
    for sid, group in by_session.items():
        start = next((e for e in group if e["kind"] == "start"), None)
        if start is None:
            continue
        if not any(e["kind"] == "finish" for e in group):
            continue
        local = datetime.fromtimestamp(start["at"] / 1000, tz=zone)
        sets = _session_sets(events, sid)
        sessions.append(
            {
                "session": sid,
                "start_at": start["at"],
                "routine": start.get("routine", ""),
                "local_date": local.date().isoformat(),
                "weekday": local.strftime("%A"),
                "set_count": len(sets),
                "working_sets": sum(1 for s in sets if not s.get("warm") and (s.get("reps", 0) > 0 or s.get("failed"))),
            }
        )
    sessions.sort(key=lambda row: row["start_at"])
    return sessions


def wednesday_duplicate_pairs(sessions: list[dict], *, lookback_days: int = 60) -> list[dict]:
    cutoff = datetime.now(ZONE).date() - timedelta(days=lookback_days)
    by_date: dict[str, list[dict]] = {}
    for row in sessions:
        if row["weekday"] != "Wednesday":
            continue
        day = datetime.fromisoformat(row["local_date"]).date()
        if day < cutoff:
            continue
        by_date.setdefault(row["local_date"], []).append(row)
    candidates = []
    for local_date, day_sessions in sorted(by_date.items()):
        if len(day_sessions) != 2:
            continue
        first, second = day_sessions
        candidates.append({"local_date": local_date, "sessions": [first, second]})
    return candidates


def _rewrite_payload(event: dict, primary: str, secondary: str) -> dict | None:
    """Return updated event, or None if the row should be deleted."""
    if event.get("session") != secondary:
        return event
    kind = event["kind"]
    if kind == "start" and event.get("id") == secondary:
        return None
    if kind == "finish":
        return None
    updated = dict(event)
    updated["session"] = primary
    return updated


def merge_pair(db_path: Path | str, primary: str, secondary: str, *, dry_run: bool = False) -> dict:
    db_path = Path(db_path)
    events = reviews.read_events(sqlite3.connect(db_path))
    group_primary = [e for e in events if e.get("session") == primary or (e["kind"] == "start" and e.get("id") == primary)]
    group_secondary = [e for e in events if e.get("session") == secondary or (e["kind"] == "start" and e.get("id") == secondary)]
    if not group_primary or not group_secondary:
        raise ValueError("Could not find both sessions in the journal")
    if not any(e["kind"] == "finish" for e in group_primary + group_secondary):
        raise ValueError("Both sessions must be finished before merging")

    finish_times = [e["at"] for e in group_primary + group_secondary if e["kind"] == "finish"]
    latest_finish = max(finish_times)

    planned = {"delete": 0, "update": 0, "finish_touch": 0}
    with closing(sqlite3.connect(db_path)) as db:
        rows = db.execute("select revision, id, payload from events order by revision").fetchall()
        for revision, row_id, payload in rows:
            event = json.loads(payload)
            if event.get("session") not in (primary, secondary) and not (
                event.get("kind") == "start" and event.get("id") in (primary, secondary)
            ):
                continue
            if event.get("session") == secondary or (event.get("kind") == "start" and event.get("id") == secondary):
                rewritten = _rewrite_payload(event, primary, secondary)
                if rewritten is None:
                    planned["delete"] += 1
                    continue
                if rewritten != event:
                    planned["update"] += 1
                event = rewritten
            if event.get("session") == primary and event.get("kind") == "finish" and event["at"] < latest_finish:
                planned["finish_touch"] += 1

        summary = {
            "primary": primary,
            "secondary": secondary,
            "dry_run": dry_run,
            "planned": planned,
            "primary_sets": len(_session_sets(events, primary)),
            "secondary_sets": len(_session_sets(events, secondary)),
        }
        if dry_run:
            return summary

        backup_dir = db_path.parent / "backups"
        snapshot = backup.snapshot(db_path, backup_dir)
        summary["backup"] = str(snapshot)
        try:
            db.execute("begin immediate")
            for revision, row_id, payload in rows:
                event = json.loads(payload)
                touched = event.get("session") in (primary, secondary) or (
                    event.get("kind") == "start" and event.get("id") in (primary, secondary)
                )
                if not touched:
                    continue
                if event.get("session") == secondary or (
                    event.get("kind") == "start" and event.get("id") == secondary
                ):
                    rewritten = _rewrite_payload(event, primary, secondary)
                    if rewritten is None:
                        db.execute("delete from events where revision=?", (revision,))
                        continue
                    event = rewritten
                if event.get("session") == primary and event.get("kind") == "finish" and event["at"] < latest_finish:
                    event = dict(event)
                    event["at"] = latest_finish
                db.execute(
                    "update events set payload=? where revision=?",
                    (json.dumps(event, sort_keys=True, allow_nan=False), revision),
                )
            if db.execute("pragma integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("integrity check failed after merge")
            db.commit()
        except Exception:
            db.rollback()
            raise
        merged_events = reviews.read_events(db)
        summary["merged_sets"] = len(_session_sets(merged_events, primary))
        return summary


def run(mode: str, db_path: Path) -> int:
    db_path = Path(db_path)
    events = reviews.read_events(sqlite3.connect(db_path))
    sessions = finished_sessions(events)
    if mode == "inspect-wednesday-duplicates":
        pairs = wednesday_duplicate_pairs(sessions)
        _log({"mode": mode, "finished_sessions": sessions, "wednesday_pairs": pairs})
        return 0

    if mode == "merge-wednesday-duplicates":
        pairs = wednesday_duplicate_pairs(sessions)
        if len(pairs) != 1:
            _log(
                {
                    "mode": mode,
                    "status": "skipped",
                    "reason": "ambiguous" if pairs else "no_matching_pair",
                    "wednesday_pairs": pairs,
                }
            )
            return 1 if pairs else 0
        first, second = pairs[0]["sessions"]
        primary, secondary = (first, second) if first["start_at"] <= second["start_at"] else (second, first)
        result = merge_pair(db_path, primary["session"], secondary["session"], dry_run=False)
        _log({"mode": mode, "status": "merged", **result, "local_date": pairs[0]["local_date"]})
        return 0

    if mode.startswith("merge-sessions:"):
        _, primary, secondary = mode.split(":", 2)
        result = merge_pair(db_path, primary, secondary, dry_run=False)
        _log({"mode": mode, "status": "merged", **result})
        return 0

    if mode.startswith("dry-merge-sessions:"):
        _, primary, secondary = mode.split(":", 2)
        result = merge_pair(db_path, primary, secondary, dry_run=True)
        _log({"mode": mode, "status": "dry_run", **result})
        return 0

    _log({"mode": mode, "status": "error", "reason": "unknown_mode"})
    return 2


if __name__ == "__main__":
    target = Path(os.getenv("GYM_DB", "/tmp/gym-dev.db"))
    sys.exit(run(os.environ.get("GYM_MAINTENANCE", ""), target))