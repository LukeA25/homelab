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


@pytest.mark.asyncio
async def test_real_reminder_dispatch_after_cutover():
    from uuid import uuid4
    from app import devices, dispatch, migrations, registry, tools

    migrations.apply()
    devices.enroll("phone", ["nova.automations"])
    device = devices.Device("phone", "Phone", ("nova.automations",))
    names = {t["name"] for t in registry.model_tools(registry.for_device(device))}
    assert {"list_reminders", "change_reminder", "change_automation", "record_reminder_plan"} <= names

    async def call(name, **args):
        ctx = tools.CallContext(device, "session", uuid4().hex, "Explicit test")
        result = await dispatch.call(name, args, ctx)
        assert result["ok"], result
        return result["result"]

    due = datetime.now(nova_config.zone()) + timedelta(days=1)
    rule = await call("change_automation", action="add", instruction="Pack shoes on gym days")
    assert not rule["scheduled"]
    await call("record_reminder_plan", date=due.date().isoformat(), plan="Going to the gym")
    item = await call("change_reminder", action="add", at=due.isoformat(), title="Gym", body="Pack shoes")
    assert item["status"] == "scheduled"
    await call("change_reminder", action="edit", id=item["id"], at=due.isoformat(), title="Gym", body="Pack socks")
    assert (await call("list_reminders"))["reminders"][0]["body"] == "Pack socks"
    await call("change_reminder", action="remove", id=item["id"])
    assert not (await call("list_reminders"))["reminders"]
    removed = await call("change_automation", action="remove", id=rule["id"])
    assert removed["note"] == "Removed rule."


def test_relative_reminder_uses_server_clock():
    before = datetime.now(nova_config.zone())
    args = {"action": "add", "delay_minutes": 2, "title": "Test", "body": "Test"}
    result = automations.change_reminder(args, CTX)
    due = datetime.fromisoformat(result["at"])
    assert before.timestamp() + 120 <= due.timestamp() <= datetime.now(nova_config.zone()).timestamp() + 120
    with pytest.raises(ValueError, match="exactly one"):
        automations.change_reminder({**args, "at": result["at"]}, CTX)
