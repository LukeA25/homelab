from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import automation_planner, automations, notifications, nova_config, store


CTX = SimpleNamespace(user_text="Explicit test request")


@pytest.mark.asyncio
@pytest.mark.parametrize("migrated", [False, True])
async def test_dated_gym_plan_schedules_then_cancel_reconciles(monkeypatch, migrated):
    if migrated:
        from app import migrations
        migrations.apply()
    now = datetime.now(nova_config.zone())
    day = now.date() + timedelta(days=1)
    due = (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    saved = automations.change_rule({"action": "add", "instruction": "Remind me to bring creatine at 9 on gym days."}, CTX)
    automations.record_plan({"date": day.isoformat(), "plan": "I am going to the gym."}, CTX)

    async def reason(data, _timeout):
        cancelled = "skipping" in (data["explicit_dated_plan"] or "")
        should_schedule = data["date"] == day.isoformat() and not cancelled
        return [{"id": saved["id"], "decision": "schedule" if should_schedule else "cancel",
                 "at": due.isoformat() if should_schedule else None,
                 "title": "Bring creatine", "body": "Pack it for the gym.", "mode": "reminder"}]

    monkeypatch.setattr(automation_planner, "reason", AsyncMock(side_effect=reason))
    monkeypatch.setattr(automation_planner, "goals", AsyncMock(return_value={}))
    await automation_planner.tick()
    assert [item["at"] for item in automations.listing()["reminders"]] == [due.isoformat()]
    await automation_planner.tick()
    assert len(automations.listing()["reminders"]) == 1

    automations.record_plan({"date": day.isoformat(), "plan": "I am skipping the gym."}, CTX)
    await automation_planner.tick()
    assert not automations.listing()["reminders"]
    assert saved["id"] in automations.read()


def test_personal_and_homework_queue_can_coexist():
    now = datetime.now(nova_config.zone())
    due = now - timedelta(minutes=1)
    with automations.connection(transaction=True) as db:
        notifications.schema(db)
        automations.insert(db, "voice-example", None, due, "Reminder", "Test")
    automations.queue_due()

    with automations.connection(transaction=True) as db:
        notifications.record_homework(db, {"id": "h", "local_day": now.date().isoformat(),
                                           "expires": now.timestamp() + 60}, 1, now.timestamp())
        assert db.execute("SELECT status FROM notifications WHERE event='voice-example'").fetchone()[0] == "queued"


def test_config_preserves_environment_defaults_and_rejects_trusted_keys(monkeypatch):
    monkeypatch.setenv("DISPLAY_TZ", "America/New_York")
    nova_config.ensure_file()
    nova_config.update("event_poll_seconds", "15", reason="test", evidence=None)
    monkeypatch.setenv("DISPLAY_TZ", "UTC")
    assert nova_config.load()["timezone"] == "UTC"
    assert nova_config.load()["event_poll_seconds"] == 15
    assert "timezone" not in store.path(nova_config.PATH).read_text()
    with pytest.raises(ValueError):
        nova_config.update("openai_api_key", "test", reason="test", evidence=None)
