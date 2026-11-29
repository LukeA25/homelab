"""Read the gym journal's stored review for Nova discussion."""
import os

import httpx


async def _read(resource):
    token = os.getenv("GYM_NOVA_TOKEN")
    if not token:
        return {"available": False, "reason": "Gym report access has not been configured."}
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(os.getenv("GYM_BASE_URL", "http://gym-app:8015") + "/api/nova/" + resource,
                                    headers={"Authorization": "Bearer " + token})
        response.raise_for_status()
        return response.json()


async def weekly_review():
    return await _read("review")


async def goals():
    return await _read("goals")
