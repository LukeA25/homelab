from __future__ import annotations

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
    body = {
        "title": title,
        "courseCode": course_code,
        "due": due,
        "source": "voice",
        "notes": notes or "",
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.post(
            f"{cfg['homework_base_url']}/api/assignments",
            json=body,
        )
        if resp.status_code >= 400:
            detail = resp.text
            try:
                detail = resp.json().get("detail", detail)
            except Exception:
                pass
            raise RuntimeError(str(detail))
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
