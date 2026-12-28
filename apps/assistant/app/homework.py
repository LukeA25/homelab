from __future__ import annotations

import re
from typing import Any

import httpx

from .config import settings


async def list_assignments(limit: int = 8) -> dict[str, Any]:
    cfg = settings()
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(f"{cfg['homework_base_url']}/api/assignments")
        resp.raise_for_status()
        data = resp.json()
    items = data.get("assignments") or []
    open_items = [a for a in items if not a.get("done")][:limit]
    return {
        "open_count": data.get("openCount", len(open_items)),
        "due_today": data.get("dueTodayCount", 0),
        "overdue": data.get("overdueCount", 0),
        "assignments": [
            {
                "id": a.get("id"),
                "estimateMinutes": a.get("estimateMinutes"),
                "title": a.get("title"),
                "course": a.get("courseName") or a.get("courseCode"),
                "due": a.get("due"),
                "day_label": a.get("dayLabel"),
            }
            for a in open_items
        ],
    }


async def create_assignment(
    title: str,
    course_code: str,
    due: str,
    notes: str | None = None,
) -> dict[str, Any]:
    cfg = settings()
    base = cfg["homework_base_url"]
    course_code = course_code.strip()
    body = {
        "title": title,
        "courseCode": course_code,
        "due": due,
        "source": "voice",
        "notes": notes or "",
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        # Accept a spoken course number only when the actual catalog resolves it.
        if re.fullmatch(r"[0-9]+[a-zA-Z]?", course_code):
            catalog = await client.get(f"{base}/api/courses")
            catalog.raise_for_status()
            codes = [item["code"] for item in catalog.json()["courses"]]
            matches = [code for code in codes if code.casefold() == course_code.casefold()]
            if not matches:
                matches = [
                    code for code in codes
                    if re.split(r"[\s-]+", code.strip())[-1].casefold() == course_code.casefold()
                ]
            if len(matches) != 1:
                question = (
                    f"Which course did you mean: {', '.join(matches[:5])}?"
                    if matches else f"I couldn't find course {course_code}. What's the full course code?"
                )
                return {"ok": False, "question": question}
            body["courseCode"] = matches[0]
        resp = await client.post(
            f"{base}/api/assignments",
            json=body,
        )
        if resp.status_code in (400, 422):
            try:
                detail = resp.json().get("detail")
            except ValueError:
                detail = None
            return {"ok": False, "error": (
                detail[:240] if isinstance(detail, str) else "Homework rejected the assignment details."
            )}
        resp.raise_for_status()
        return resp.json()


async def get_assignment(args, ctx):
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(settings()["homework_base_url"] + "/api/assignments")
        response.raise_for_status()
        for item in response.json()["assignments"]:
            if item["id"] == args["id"]:
                return item
    raise ValueError("Assignment not found")


async def edit_assignment(args, ctx):
    changes = {k: v for k, v in args.items() if k != "id"}
    if not changes:
        raise ValueError("Specify an assignment change")
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.patch(f"{settings()['homework_base_url']}/api/assignments/{args['id']}", json=changes)
        response.raise_for_status()
        return response.json()


async def delete_assignment(args, ctx):
    suffix = "/series" if args["target"] == "entire series" else ""
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.delete(f"{settings()['homework_base_url']}/api/assignments/{args['id']}{suffix}")
        response.raise_for_status()
        return {"deleted": args["id"], "target": args["target"]}
