"""nova-config.yaml: validated behavior settings Nova may change when the user asks.

Only the keys in SCHEMA exist. Models, budget, credentials, endpoints and
guardrails are deliberately absent: they are trusted configuration in .env and
capabilities.yaml, out of Nova's reach.
"""

from __future__ import annotations

import os
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any

import yaml

from . import audit, store

PATH = "nova-config.yaml"
HEADER = "# Nova behavior settings. Unset keys use deployment defaults.\n"
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
VOICES = ("alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar")
CHECKIN = ("off", "preview", "on")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "off")

SCHEMA: dict[str, dict[str, Any]] = {
    "timezone": {"default": "America/Chicago", "env": "DISPLAY_TZ", "kind": "timezone", "about": "IANA timezone for Nova's schedule."},
    "event_poll_seconds": {"default": 20, "env": "NOVA_ENGINE_POLL_SECONDS", "kind": "integer", "bounds": (5, 120), "about": "Seconds between scheduled checks."},
    "planner_retry_minutes": {"default": 5, "kind": "integer", "bounds": (1, 60), "about": "Delay before retrying a failed planning pass."},
    "planner_timeout_seconds": {"default": 45, "kind": "integer", "bounds": (10, 120), "about": "Maximum wait for a planning model response."},
    "focus_freshness_hours": {"default": 24, "kind": "integer", "bounds": (1, 48), "about": "Maximum age of a phone Focus report before holding pushes."},
    "reminder_expiry_minutes": {"default": 120, "kind": "integer", "bounds": (5, 720), "about": "How long an undelivered personal reminder stays relevant."},
    "homework_check_times": {"default": "18:15,20:00,22:00,23:00", "kind": "times", "about": "Daily local homework checks, comma-separated HH:MM. Set before daily planning."},
    "daily_planner_time": {"default": "08:00", "kind": "time", "about": "When the daily plan is prepared (HH:MM, 24-hour)."},
    "planning_window_start": {"default": "09:00", "kind": "time", "about": "Preferred time for planning conversations."},
    "weekly_review_day": {"default": "off", "kind": "choice", "choices": DAYS, "about": "Day for an optional weekly review, or off."},
    "weekly_review_time": {"default": "18:00", "kind": "time", "about": "Time of the weekly review."},
    "morning_checkin": {"default": "preview", "kind": "choice", "choices": CHECKIN, "about": "Morning check of the day and goals. preview decides without notifying."},
    "morning_checkin_time": {"default": "08:00", "kind": "time", "about": "Local time of the morning check."},
    "weekly_checkin": {"default": "preview", "kind": "choice", "choices": CHECKIN, "about": "Weekly review invitation, placed in free weekend time."},
    "weekly_checkin_day": {"default": "saturday", "kind": "choice", "choices": DAYS[:-1], "about": "First day the weekly review can be offered."},
    "weekly_checkin_time": {"default": "10:00", "kind": "time", "about": "Local time the weekly review is first considered."},
    "evening_checkin": {"default": "preview", "kind": "choice", "choices": CHECKIN, "about": "Evening check for useful follow-up."},
    "evening_checkin_time": {"default": "23:00", "kind": "time", "about": "Local time of the evening check."},
    "adaptive_checkin": {"default": "preview", "kind": "choice", "choices": CHECKIN, "about": "Daytime check after a meaningful change to plans or goals."},
    "checkin_expiry_minutes": {"default": 240, "kind": "integer", "bounds": (30, 720), "about": "How long a daily check-in stays relevant."},
    "checkin_followup_minutes": {"default": 180, "kind": "integer", "bounds": (30, 1440), "about": "Wait before a weekly review nudge."},
    "checkin_followup_limit": {"default": 2, "kind": "integer", "bounds": (0, 2), "about": "Maximum weekly review nudges."},
    "voice": {"default": "marin", "kind": "choice", "choices": VOICES, "about": "Nova's speaking voice for new live sessions."},
}


def _validate(key: str, value: Any) -> str | int:
    spec = SCHEMA.get(key)
    if spec is None:
        raise ValueError(f"unknown setting {key}; allowed: {', '.join(SCHEMA)}")
    value = str(value).strip().lower() if spec["kind"] == "choice" else str(value).strip()
    if spec["kind"] == "integer":
        lo, hi = spec["bounds"]
        if not value.isascii() or not value.isdecimal() or len(value) > 4 or not lo <= int(value) <= hi:
            raise ValueError(f"{key} must be an integer between {lo} and {hi}")
        return int(value)
    if spec["kind"] == "timezone":
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError(f"{key} must be a valid IANA timezone") from exc
    if spec["kind"] == "times":
        slots = [v.strip() for v in value.split(",")]
        if len(slots) > 8 or slots != sorted(set(slots)) or not all(_TIME.fullmatch(v) for v in slots):
            raise ValueError("Use up to eight distinct HH:MM times in ascending order")
        return ",".join(slots)
    if spec["kind"] == "time" and not _TIME.match(value):
        raise ValueError(f"{key} must be HH:MM in 24-hour time")
    if spec["kind"] == "choice" and value not in spec["choices"]:
        raise ValueError(f"{key} must be one of {', '.join(spec['choices'])}")
    return value


def _read(*, strict=False) -> dict[str, Any]:
    target = store.path(PATH)
    try:
        parsed = yaml.safe_load(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except yaml.YAMLError as exc:
        if strict:
            raise ValueError("Repair the malformed nova-config.yaml before editing its settings") from exc
        return {}
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        if strict:
            raise ValueError("nova-config.yaml must contain a mapping")
        return {}
    return parsed


def ensure_file() -> None:
    target = store.path(PATH)
    with store.file_lock(target):
        if not target.exists():
            store.atomic_write(target, HEADER + "{}\n")


def load() -> dict[str, Any]:
    raw = _read()
    out = {}
    for key, spec in SCHEMA.items():
        try:
            fallback = os.getenv(spec["env"], spec["default"]) if "env" in spec else spec["default"]
            out[key] = _validate(key, raw.get(key, fallback))
        except ValueError:
            try:
                out[key] = _validate(key, fallback)
            except ValueError:
                out[key] = spec["default"]
    return out


def zone() -> ZoneInfo:
    return ZoneInfo(load()["timezone"])


def voice(*, home=False) -> str:
    if home and "voice" not in _read():
        return "cedar"
    return load()["voice"]


def describe() -> list[dict[str, Any]]:
    current = load()
    return [
        {"key": k, "value": current[k], "about": s["about"], **({"choices": list(s["choices"])} if "choices" in s else {})}
        for k, s in SCHEMA.items()
    ]


def update(key: str, value: Any, *, reason: str, evidence: str | None) -> dict[str, Any]:
    value = _validate(key, value)
    target = store.path(PATH)
    with store.file_lock(target):
        raw = _read(strict=True)
        old = load()[key]
        if raw.get(key) == value:
            return {"ok": True, "changed": False, "key": key, "value": value}
        raw[key] = value
        store.atomic_write(target, HEADER + yaml.safe_dump(raw, sort_keys=True))
    audit.state_change(store_name="config", reason=reason, explicit=True, evidence=evidence, key=key, old=old, new=value)
    return {"ok": True, "changed": True, "key": key, "old": old, "value": value}
