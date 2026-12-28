from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from icalendar import Calendar

from app import (
    action_history,
    automations,
    calendar_batch,
    calendar_changes,
    calendar_drafts,
    calendar_service,
    devices,
    dispatch,
    jobs,
    migrations,
    tools,
)


@pytest.fixture
def phone():
    migrations.apply()
    return devices.enroll("phone", ["*"])[0]


def ctx(device, text="please do this", thread="one"):
    return tools.CallContext(device, thread, uuid4().hex, text, action_id=uuid4().hex)


class Cloud:
    name = "Personal"
    url = "https://caldav.icloud.com/example/"

    def __init__(self):
        self.items = {}
        self.n = 0

    def search(self, **kwargs):
        return [
            SimpleNamespace(
                url=url,
                get_icalendar_component=lambda item=item: Calendar.from_ical(
                    item.raw
                ).walk("VEVENT")[0],
            )
            for url, item in self.items.items()
        ]

    def request(self, url, method="GET", headers=None, body=None):
        item = self.items.get(url)
        if method == "GET":
            return item or SimpleNamespace(status=404)
        if item:
            assert headers["If-Match"] == item.headers["ETag"]
        else:
            assert headers["If-None-Match"] == "*"
        self.n += 1
        if method == "DELETE":
            del self.items[url]
            return SimpleNamespace(status=204)
        version = {"ETag": f'"v{self.n}"'}
        self.items[url] = SimpleNamespace(status=200, headers=version, raw=body)
        return SimpleNamespace(status=201, headers=version)


@pytest.fixture
def cloud(phone, monkeypatch):
    cloud = Cloud()
    calendar_changes.select_calendars([cloud], ["Personal"])

    async def call(operation, args):
        if operation == "batch":
            return calendar_batch.execute(cloud, [cloud], args)
        assert operation == "undo"
        return calendar_batch.undo(cloud, [cloud], args)

    monkeypatch.setattr(calendar_service, "_call", call)
    return cloud


async def invoke(phone, text, **args):
    result = await dispatch.call("calendar_direct", args, ctx(phone, text))
    assert "result" in result, result
    return result["result"]


async def undo(phone, count=1):
    return await dispatch.call("undo_action", {"count": count}, ctx(phone, "Undo"))


@pytest.mark.asyncio
async def test_meeting(phone, cloud):
    draft = await invoke(
        phone,
        "Set up a meeting tomorrow with prep",
        operation="create",
        title="Meeting",
        day="2030-04-02",
        duration_minutes=30,
        prep_minutes=10,
    )
    assert draft["status"] == "awaiting_input" and not cloud.items
    assert draft["draft_id"] in calendar_drafts.context(phone, "one")
    assert not calendar_drafts.context(phone, "two")
    other = devices.enroll("two", ["*"])[0]
    reply = {
        "operation": "create",
        "draft_id": draft["draft_id"],
        "start": "2030-04-02T14:00",
    }
    assert (await invoke(other, "Tomorrow at two", **reply))["status"] == "stale"
    result = await invoke(phone, "Tomorrow at two", **reply)
    assert result["status"] == "created" and len(cloud.items) == 2
    assert result["completed"][1]["start"][11:16] == "13:50"
    assert result["completed"][0]["end"][11:16] == "14:30"
    assert (await invoke(phone, "Tomorrow at two", **reply))["status"] == "stale"
    assert (await undo(phone))["ok"] and not cloud.items


@pytest.mark.asyncio
async def test_conflict_move_cancel_and_restore(phone, cloud):
    args = {
        "operation": "create",
        "title": "Meeting",
        "start": "2030-04-02T14:00",
        "duration_minutes": 30,
        "prep_minutes": 10,
    }
    assert (await invoke(phone, "Schedule", **args))["ok"]
    clash = await invoke(
        phone,
        "Add appointment",
        operation="create",
        title="Appointment",
        start="2030-04-02T13:50",
        duration_minutes=5,
    )
    assert clash["status"] == "awaiting_input" and len(cloud.items) == 2
    assert not (
        await invoke(
            phone,
            "Add appointment",
            operation="create",
            draft_id=clash["draft_id"],
            allow_overlap=True,
        )
    )["ok"]
    assert len(cloud.items) == 2
    assert (
        await invoke(
            phone,
            "Schedule anyway",
            operation="create",
            draft_id=clash["draft_id"],
            allow_overlap=True,
        )
    )["ok"]
    assert (await undo(phone))["ok"]

    def original():
        obj = next(iter(cloud.items.values()))
        event = Calendar.from_ical(obj.raw).walk("VEVENT")[0]
        return {
            "uid": str(event["UID"]),
            "calendar": "Personal",
            "etag": obj.headers["ETag"],
            "title": "Meeting",
            "start": event.start.isoformat(),
            "end": event.end.isoformat(),
        }

    move = await invoke(
        phone,
        "Move it an hour",
        operation="edit",
        new_start="2030-04-02T15:00",
        **original(),
    )
    assert (
        move["status"] == "edited" and move["completed"][1]["start"][11:16] == "14:50"
    )
    assert (await invoke(phone, "Cancel it", operation="cancel", **original()))[
        "status"
    ] == "cancelled"
    assert not cloud.items
    assert (await undo(phone))["ok"] and len(cloud.items) == 2
    assert (await undo(phone, 2))["ok"] and not cloud.items


@pytest.mark.asyncio
async def test_task_undo_and_later_change(phone):
    for name in ("Reading", "Essay"):
        result = await dispatch.call(
            "change_plan", {"action": "task", "title": name}, ctx(phone)
        )
        assert result["ok"], result
    assert len(action_history.listing(phone)) == 2
    assert (await undo(phone, 2))["ok"]
    with automations.connection() as db:
        assert not db.execute("SELECT * FROM tasks").fetchall()
    result = await dispatch.call(
        "change_plan", {"action": "task", "title": "Later"}, ctx(phone)
    )
    with automations.connection(transaction=True) as db:
        db.execute("UPDATE tasks SET title='External'")
    assert not (await undo(phone))["ok"]


@pytest.mark.asyncio
async def test_task_reminder_restore(phone):
    due = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    result = await dispatch.call(
        "change_plan",
        {"action": "task", "title": "Reading", "remind_at": due},
        ctx(phone),
    )
    assert result["ok"], result
    task = result["result"]
    assert (
        await dispatch.call(
            "change_plan",
            {"action": "complete", "id": task["id"], "revision": task["revision"]},
            ctx(phone),
        )
    )["ok"]
    assert (await undo(phone))["ok"]
    with automations.connection() as db:
        assert (
            db.execute("SELECT status FROM personal_reminders").fetchone()[0]
            == "scheduled"
        )


@pytest.mark.asyncio
async def test_recover_lost_response_without_replaying(phone, cloud, monkeypatch):
    from unittest.mock import MagicMock

    import caldav

    original = cloud.request

    def lost(url, method="GET", **kw):
        result = original(url, method, **kw)
        if method == "PUT":
            raise TimeoutError
        return result

    monkeypatch.setattr(cloud, "request", lost)
    result = await invoke(
        phone,
        "Add it",
        operation="create",
        title="Meeting",
        start="2030-04-02T14:00",
        duration_minutes=30,
    )
    assert result["status"] == "unknown"
    client = MagicMock()
    client.__enter__.return_value.principal.return_value.calendars.return_value = [
        cloud
    ]
    client.__enter__.return_value.request.side_effect = original
    monkeypatch.setattr(caldav, "DAVClient", lambda **kw: client)
    calendar_batch.reconcile_interrupted("fixture", "fixture")
    calendar_batch.reconcile_interrupted("fixture", "fixture")
    assert cloud.n == 1 and len(action_history.listing(phone)) == 1


@pytest.mark.asyncio
async def test_stale_remote_undo(phone, cloud):
    await invoke(
        phone,
        "Add it",
        operation="create",
        title="Meeting",
        start="2030-04-02T14:00",
        duration_minutes=30,
    )
    next(iter(cloud.items.values())).headers["ETag"] = '"external"'
    assert not (await undo(phone))["ok"]
    assert len(cloud.items) == 1


@pytest.mark.asyncio
async def test_draft_expiry_and_cancel(phone, cloud):
    draft = await invoke(phone, "Schedule lunch", operation="create", title="Lunch")
    with jobs.transaction() as db:
        db.execute("UPDATE action_drafts SET expires=0")
    assert (
        await invoke(
            phone, "Tomorrow at 2", operation="create", draft_id=draft["draft_id"]
        )
    )["status"] == "stale"
    assert not cloud.items


@pytest.mark.asyncio
async def test_wake_and_archive_undo(phone):
    result = await dispatch.call(
        "change_wake",
        {"day": "2099-01-02", "time": "09:30", "scope": "once"},
        ctx(phone),
    )
    assert result["ok"]
    assert (await undo(phone))["ok"]
    with automations.connection() as db:
        assert not db.execute("SELECT * FROM wake_overrides").fetchall()
    goal = await dispatch.call(
        "change_plan",
        {
            "action": "goal",
            "title": "Study",
            "metric": "frequency",
            "cadence": "week",
            "target": 2,
        },
        ctx(phone),
    )
    assert goal["ok"]
    values = goal["result"]
    result = await dispatch.call(
        "archive_goal", {"id": values["id"], "revision": values["revision"]}, ctx(phone)
    )
    assert result["ok"]
    assert (await undo(phone))["ok"]
    with automations.connection() as db:
        assert not db.execute("SELECT archived FROM goals").fetchone()[0]


def test_undo_api_is_owned_and_idempotent(phone):
    from fastapi.testclient import TestClient

    from app import main

    _, secret = devices.enroll("owner", ["*"])
    _, other = devices.enroll("other", ["*"])
    headers = {"X-Assistant-Token": secret, "Idempotency-Key": uuid4().hex}
    with TestClient(main.app) as client:
        request = client.post(
            "/api/v2/plan/change_plan",
            headers=headers,
            json={"action": "task", "title": "Fixture"},
        )
        assert request.status_code == 200
        key = client.get("/api/v2/actions", headers=headers).json()["actions"][0]["id"]
        assert not client.get(
            "/api/v2/actions", headers={"X-Assistant-Token": other}
        ).json()["actions"]
        url = f"/api/v2/actions/{key}/undo"
        assert not client.post(
            url, headers={**headers, "X-Assistant-Token": other}
        ).json()["ok"]
        for _ in range(2):
            assert client.post(url, headers=headers).json()["ok"]


def test_v4_to_v5_resume(phone, monkeypatch, before_schema7):
    from app import store

    before_schema7()

    for name, tables in {
        "events.db": ["calendar_batches", "calendar_parts", "action_history"],
        "nova.db": ["action_drafts"],
    }.items():
        with store.connect(name) as db:
            for table in tables:
                db.execute(f"DROP TABLE {table}")
            if name == "nova.db":
                db.execute("DROP TABLE voice_steps")
                db.execute("DROP TABLE voice_work")
            db.execute("DELETE FROM schema_migrations WHERE version>=5")
    migrations.marker().write_text('{"version":4,"state":"active"}')
    original = migrations.upgrade_actions

    def interrupt(db, name):
        if name == "events.db":
            raise InterruptedError
        original(db, name)

    monkeypatch.setattr(migrations, "upgrade_actions", interrupt)
    with pytest.raises(InterruptedError):
        migrations.apply()
    monkeypatch.setattr(migrations, "upgrade_actions", original)
    migrations.apply()
    migrations.apply()
    migrations.verify()


@pytest.mark.asyncio
async def test_second_week_overlap(phone, cloud):
    args = {"operation": "create", "duration_minutes": 30}
    await invoke(
        phone, "Add appointment", title="Appointment", start="2030-04-09T14:00", **args
    )
    result = await invoke(
        phone,
        "Weekly meeting",
        title="Meeting",
        start="2030-04-02T14:00",
        frequency="weekly",
        **args,
    )
    assert result["status"] == "awaiting_input" and len(cloud.items) == 1


@pytest.mark.asyncio
async def test_call_default_duration(phone, cloud):
    result = await invoke(phone, "Schedule a call with Jake at 2", operation="create",
                          title="Call with Jake",start="2030-04-02T14:00:00-05:00")
    assert len(cloud.items) == 1, result
    event = Calendar.from_ical(next(iter(cloud.items.values())).raw).walk("VEVENT")[0]
    assert event["DTEND"].dt-event["DTSTART"].dt == timedelta(minutes=30)
