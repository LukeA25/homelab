from __future__ import annotations

import re
from typing import Any

import httpx

from .config import settings


async def list_assignments(
    limit: int = 8, *, query="", include_completed=False
) -> dict[str, Any]:
    cfg = settings()
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(f"{cfg['homework_base_url']}/api/assignments")
        resp.raise_for_status()
        data = resp.json()
    items = data.get("assignments") or []
    terms = set(words(query))
    open_items = [
        a
        for a in items
        if (include_completed or not a.get("done"))
        and terms.issubset(
            words(
                " ".join(a.get(k) or "" for k in ("title", "courseCode", "courseName"))
            )
        )
    ][:limit]
    return {
        "open_count": data.get("openCount", len(open_items)),
        "due_today": data.get("dueTodayCount", 0),
        "overdue": data.get("overdueCount", 0),
        "assignments": [
            {
                "id": a.get("id"),
                "done": bool(a.get("done")),
                "courseCode": a.get("courseCode"),
                "estimateMinutes": a.get("estimateMinutes"),
                "title": a.get("title"),
                "course": a.get("courseName") or a.get("courseCode"),
                "due": a.get("due"),
                "day_label": a.get("dayLabel"),
            }
            for a in open_items
        ],
    }


def words(label):
    # Spoken course names vary between singular and plural.
    return [
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
        for w in re.findall(r"[a-z]+|[0-9]+", label.casefold())
    ]


async def resolve_course(client, body):
    label = body["courseCode"]
    catalog = await client.get(settings()["homework_base_url"] + "/api/courses")
    catalog.raise_for_status()
    courses = catalog.json()["courses"]
    tokens = words(label)
    exact = [c for c in courses if words(c["code"]) == tokens]
    subject = set(tokens) - {"my", "the", "class", "course", "for"}
    matches = exact or [
        c
        for c in courses
        if subject and subject.issubset(words(c["code"]) + words(c.get("name") or ""))
    ]
    if len(matches) == 1:
        body["courseCode"] = matches[0]["code"]
        return None
    choices = ", ".join(c["code"] for c in (matches or courses)[:6])
    return {
        "ok": False,
        "question": f"Which course did you mean — {choices}?"
        if choices
        else "There are no courses in Homework yet.",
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
        unresolved = await resolve_course(client, body)
        if unresolved:
            return unresolved
        resp = await client.post(
            f"{base}/api/assignments",
            json=body,
        )
        if resp.status_code in (400, 422):
            try:
                detail = resp.json().get("detail")
            except ValueError:
                detail = None
            return {
                "ok": False,
                "error": (
                    detail[:240]
                    if isinstance(detail, str)
                    else "Homework rejected the assignment details."
                ),
            }
        resp.raise_for_status()
        return resp.json()


async def get_assignment(args, ctx):
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(
            settings()["homework_base_url"] + "/api/assignments"
        )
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
        if "courseCode" in changes:
            unresolved = await resolve_course(client, changes)
            if unresolved:
                return unresolved
        response = await client.patch(
            f"{settings()['homework_base_url']}/api/assignments/{args['id']}",
            json=changes,
        )
        response.raise_for_status()
        return response.json()


async def describe(args):
    """Name an assignment for a deletion decision, including any lookalikes."""
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(
            settings()["homework_base_url"] + "/api/assignments"
        )
        response.raise_for_status()
        rows = response.json()["assignments"]
    item = next(r for r in rows if r["id"] == args["id"])
    title = item["title"].casefold()
    twins = sum(
        r["id"] != item["id"] and not r.get("done") and r["title"].casefold() == title
        for r in rows
    )
    label = f'the {item["courseCode"]} assignment "{item["title"]}" due {item["due"]}'
    if args["target"] == "entire series":
        label = f"every assignment in the series for {label}"
    if twins:
        label += f" ({twins} other open with the same title)"
    return label


async def delete_assignment(args, ctx):
    suffix = "/series" if args["target"] == "entire series" else ""
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.delete(
            f"{settings()['homework_base_url']}/api/assignments/{args['id']}{suffix}"
        )
        response.raise_for_status()
        return {"deleted": args["id"], "target": args["target"]}
