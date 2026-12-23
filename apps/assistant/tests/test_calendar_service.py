from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import caldav
import pytest

from app import calendar_service, dispatch


@pytest.mark.asyncio
async def test_live_search_and_creation_use_private_engine(monkeypatch):
    monkeypatch.setenv("ICLOUD_CALDAV_USERNAME", "test")
    monkeypatch.setenv("ICLOUD_CALDAV_APP_PASSWORD", "test")
    monkeypatch.setattr(calendar_service.calendar_events, "fetch",
                        lambda *args, **kwargs: {"events": [{"title": kwargs["title"]}]})
    client = MagicMock()
    selected = MagicMock()
    selected.name = "Spiritual"
    selected.url = "https://caldav.icloud.com/testing/"
    client.__enter__.return_value.principal.return_value.calendars.return_value = [selected]
    monkeypatch.setattr(caldav, "DAVClient", lambda **kwargs: client)
    async with calendar_service.serve():
        result = await calendar_service.search_events(
            {"title": "Retreat", "start_date": "2099-01-01", "through_date": "2099-02-01"}, None)
        assert result["events"] == [{"title": "Retreat"}]
        result = await calendar_service.list_calendars({},None)
        assert result["calendars"] == ["Spiritual"]


def test_calendar_writes_use_one_automatic_tool():
    assert [c.name for c in dispatch.registry.load().values() if c.scope=="calendar.write"]==["calendar_direct"]
    assert dispatch.registry.get("calendar_direct").policy=="automatic"


@pytest.mark.parametrize("operation", ["cancel", "edit"])
def test_conditional_calendar_change(operation):
    from icalendar import Calendar
    client = MagicMock()
    cal = SimpleNamespace(url="https://caldav.icloud.com/cal/")
    cal.search = lambda **kw: [SimpleNamespace(url=cal.url + "one.ics")]
    current = SimpleNamespace(status=200, headers={"ETag": '"v1"'}, raw="""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:one
SUMMARY:Retreat
DTSTART;VALUE=DATE:20990101
DTEND;VALUE=DATE:20990102
END:VEVENT
END:VCALENDAR
""")
    args = dict(title="Retreat", start="2099-01-01", end="2099-01-02", new_title="New",
                new_start="2099-01-03", new_end="2099-01-04")
    client.request.side_effect = [current, SimpleNamespace(status=204), current]
    result = calendar_service.revise_event(client, cal, args, operation)
    assert result["status"] in {"edited", "cancelled"}
    assert client.request.call_args.kwargs["headers"]["If-Match"] == '"v1"'
    if operation == "edit":
        assert str(Calendar.from_ical(client.request.call_args.kwargs["body"]).walk("VEVENT")[0]["SUMMARY"]) == "New"
    current.raw = current.raw.replace("UID:one", "UID:one\nRRULE:FREQ=WEEKLY")
    assert calendar_service.revise_event(client, cal, args, operation)["status"] == "conflict"
    assert client.request.call_count == 3
