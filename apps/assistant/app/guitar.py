"""Bounded guitar library operations on the private app network."""

import httpx

BASE = "http://guitar-app:8000/api/"


def compact(row):
    return {key: row[key] for key in ("id", "title", "artist", "status", "lastPracticed", "name", "songIds")
            if key in row}


def library(resource, method):
    async def handler(args, ctx):
        url = BASE + resource
        if method in {"PATCH", "DELETE"}:
            url += "/" + str(args["id"])
        if method == "DELETE" and not ctx.approval_id:
            raise ValueError("Deletion requires approval")
        body = {k: v for k, v in args.items() if k not in {"id", "query"}}
        if method == "PATCH" and not body:
            raise ValueError("Specify a change")
        async with httpx.AsyncClient(timeout=8) as client:
            if "songIds" in body:
                songs = await client.get(BASE + "songs")
                songs.raise_for_status()
                ids = {row["id"] for row in songs.json()}
                if not set(body["songIds"]) <= ids:
                    return {"ok": False, "error": "Unknown song ID"}
            result = await client.request(method, url, json=body or None)
            result.raise_for_status()
        if method == "DELETE":
            return {"deleted": args["id"]}
        if method == "GET":
            term = args.get("query", "").casefold()
            rows = [compact(row) for row in result.json() if term in " ".join(
                row.get(k, "") for k in ("name", "title", "artist")).casefold()]
            return {"count": len(rows), resource: rows[:25]}
        return compact(result.json())
    return handler
