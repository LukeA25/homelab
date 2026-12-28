import json

import httpx
import pytest

from app import dispatch, homework
from app.tools import CallContext


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "courses,status,expected_code",
    [
        (["MATH 2810"], 201, "MATH 2810"),
        (["MATH 2810", "PHYS 2810"], None, None),
        ([], None, None),
        (["MATH 2810"], 400, "MATH 2810"),
        (["MATH 2810"], 503, "MATH 2810"),
    ],
)
async def test_homework_creation_with_spoken_course(
    monkeypatch, courses, status, expected_code
):
    requests = []

    def respond(request):
        if request.url.path == "/api/courses":
            return httpx.Response(200, json={"courses": [{"code": code} for code in courses]})
        requests.append(json.loads(request.content)["courseCode"])
        if status == 201:
            return httpx.Response(201, json={"id": 1})
        return httpx.Response(status, json={"detail": "Check the due date."})

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(homework.httpx, "AsyncClient", lambda **_: client)
    output = await dispatch._run(
        "add_homework", {"course_code": "2810", "title": "Test", "due": "2026-12-28"},
        CallContext(None, None, None),
    )
    assert requests == ([expected_code] if expected_code else [])
    if status == 201:
        assert output["ok"]
    elif status == 503:
        assert output["status"] == "outcome_unknown"
    elif status == 400:
        assert not output["ok"]
        assert output["result"]["error"] == "Check the due date."
    else:
        assert not output["ok"]
        assert output["result"]["question"]


def test_course_names_match_across_plurals():
    assert set(homework.words("VR projects")) <= set(homework.words("CS 4249 VR Project"))
    assert homework.words("class") == ["class"]
