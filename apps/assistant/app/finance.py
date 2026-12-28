"""Cached finance data and isolated app-local ledger operations."""

from __future__ import annotations

from typing import Any

import os
import httpx

from .config import settings


async def get_summary() -> dict[str, Any]:
    cfg = settings()
    url = f"{cfg['dashboard_base_url']}/api/finance/summary"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()

    focus = [
        {
            "name": t.get("name"),
            "spent": t.get("spent"),
            "budgeted": t.get("budgeted"),
            "remaining": t.get("remaining"),
        }
        for t in (data.get("focus") or [])
    ]
    return {
        "connected": bool(data.get("connected")),
        "month_label": data.get("month_label"),
        "spent": data.get("spent"),
        "budgeted": data.get("budgeted"),
        "remaining": data.get("remaining"),
        "pct_used": data.get("pct_used"),
        "cash_total": data.get("cash_total"),
        "focus": focus,
        "error": data.get("error"),
    }


def ledger(operation):
    async def handler(args, ctx):
        if operation == "edit" and not {"amount", "date", "name"}.intersection(args):
            return {"ok": False, "error": "Specify a ledger change."}
        token = os.getenv("FINANCE_NOVA_TOKEN")
        if not token:
            return {"ok": False, "error": "Finance integration is not configured"}
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            response = await client.post("http://finance-app:8000/api/nova/" + operation,
                                         headers={"Authorization": "Bearer " + token}, json=args)
            if 400 <= response.status_code < 500:
                return {"ok": False, "error": "Finance rejected the request", "status_code": response.status_code}
            response.raise_for_status()
            return response.json()

    return handler
