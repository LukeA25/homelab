"""Run inside each service after schema upgrade, while interactive writes are held."""

import argparse
import asyncio
import logging
import os
from datetime import datetime, timedelta

from . import (
    automations,
    calendar_changes,
    calendar_events,
    devices,
    goals,
    gym,
    migrations,
    schedule,
)


async def import_gym():
    source = await gym._read("attendance")
    targets = source.get("targets", [])
    if len(targets) != 1:
        raise ValueError("Review explicit Gym targets before migration")
    target = targets[0]
    with automations.connection(transaction=True) as db:
        primary = db.execute("SELECT device FROM push_primary WHERE id=1").fetchone()
        device = devices.get_active(primary[0]) if primary else None
        if not device or not all(
            device.allows(s) for s in ("gym.read", "planning.write", "planning.read")
        ):
            raise ValueError("Verify the owner's Gym and planning access")
        zone = schedule.zone_for(db)
        day = datetime.fromtimestamp(target["at"] / 1000, zone).date()
        start = day - timedelta(days=day.weekday())
        key = "gym-target:" + target["id"]
        previous = db.execute(
            "SELECT target FROM planning_imports WHERE source=?", (key,)
        ).fetchone()
        if previous:
            return
        goal = goals.change(
            db,
            {
                "action": "goal",
                "title": "Gym attendance",
                "metric": "frequency",
                "source": "gym",
                "target": target["target"],
                "cadence": "week",
                "day": str(start),
            },
            device,
            target["at"] / 1000,
        )
        gym.import_visits(db, source["sessions"], goal, target["at"] / 1000)
        db.execute("INSERT INTO planning_imports VALUES(?,?)", (key, goal["id"]))


def pin(names):
    from caldav import DAVClient

    logging.getLogger("caldav").setLevel(logging.CRITICAL + 1)
    with DAVClient(
        url=calendar_events.ICLOUD_URL,
        username=os.environ["ICLOUD_CALDAV_USERNAME"],
        password=os.environ["ICLOUD_CALDAV_APP_PASSWORD"],
        timeout=12,
    ) as client:
        calendar_changes.select_calendars(client.principal().calendars(), names)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--gym", action="store_true")
    group.add_argument("--direct-calendars", nargs="+")
    args = parser.parse_args()
    if not migrations.active():
        parser.error("Upgrade the databases first")
    if args.gym:
        asyncio.run(import_gym())
    else:
        pin(args.direct_calendars)
