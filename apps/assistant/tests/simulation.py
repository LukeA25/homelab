"""Synthetic days for check-in evaluation. Everything runs in a temporary data directory.

Run real-model samples with scripts/nova-simulate.py. No live store, app or push is reachable.
"""

import json
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import uuid4
from zoneinfo import ZoneInfo

from app import automations, availability, devices, evidence, goals, migrations, notifications, passes, tasks

VERSION = 1
HOME = "America/Chicago"
SCOPES = ["planning.read", "planning.write", "calendar.read", "gym.read", "homework.read", "nova.automations",
          "app.home", "nova.profile", "nova.memory", "nova.config", "location.read"]


class World:
    def __init__(self, now, zone=HOME):
        self.zone = ZoneInfo(zone)
        self.moment = datetime.fromisoformat(now).replace(tzinfo=self.zone)
        self.now = self.moment.timestamp()
        self.events, self.assignments = [], []
        self.synced = self.moment - timedelta(minutes=5)
        self.offline = set()
        migrations.apply()
        self.phone = devices.enroll("phone", SCOPES)[0]
        with automations.connection(transaction=True) as db:
            notifications.schema(db)
            db.execute("INSERT OR REPLACE INTO push_primary VALUES(1,?,'fixture')", (self.phone.id,))
            if zone != HOME:
                db.execute("INSERT OR REPLACE INTO travel_zone VALUES(1,?,?)", (zone, self.now))

    @property
    def sources(self):
        world = self

        class Fixture(evidence.Sources):
            @staticmethod
            def calendar():
                if "calendar" in world.offline:
                    return None
                start = world.moment.replace(hour=0, minute=0) - timedelta(days=7)
                return {"updated_at": world.synced.isoformat(), "start": start.isoformat(),
                        "end": (start + timedelta(days=16)).isoformat(), "events": world.events, "cancelled": []}

            @staticmethod
            async def homework():
                if "homework" in world.offline:
                    raise OSError
                return {"assignments": world.assignments}

            @staticmethod
            async def gym():
                return None if "gym" in world.offline else {"synced": True}

        return Fixture

    def at(self, value):
        """HH:MM today, or +N HH:MM for another day."""
        shift, _, wall = value.rpartition(" ")
        day = self.moment.date() + timedelta(days=int(shift or 0))
        return datetime.combine(day, datetime.strptime(wall, "%H:%M").time(), self.zone)

    def event(self, title, start, end, **extra):
        self.events.append({"id": sha256((title + start).encode()).hexdigest()[:32], "title": title,
                            "start": self.at(start).isoformat(), "end": self.at(end).isoformat(),
                            "calendar": "Fixture", **extra})
        self.events.sort(key=lambda e: availability.stamp(e["start"]))
        return self.events

    def cancel(self, title, start, end):
        self.events = [e for e in self.events if e["title"] != title]
        with automations.connection(transaction=True) as db:
            db.execute("INSERT INTO commitments VALUES(?,'c',?,'i',?,?,?,NULL,1,'cancelled',NULL)", (
                uuid4().hex, title, self.at(start).timestamp(), self.at(end).timestamp(), title))

    def goal(self, title, target, metric="frequency", cadence="week", done=(), tentative=(), source=None, amount=1):
        start = (self.moment - timedelta(days=60)).date()
        with automations.connection(transaction=True) as db:
            key = goals.change(db, dict(action="goal", title=title, metric=metric, cadence=cadence, target=target,
                                        unit="minutes", day=str(start), source=source), self.phone, self.now)["id"]
            for offsets, confidence in ((done, "confirmed"), (tentative, "tentative")):
                for back in offsets:
                    goals.record(db, dict(action="record", goals=[key], confidence=confidence, amount=amount,
                                          separate=True, day=str(self.moment.date() - timedelta(days=back))), self.now)
        return key

    def pause(self, key, first, last):
        with automations.connection(transaction=True) as db:
            row = db.execute("SELECT revision FROM goals WHERE id=?", (key,)).fetchone()
            day = self.moment.date()
            goals.change(db, dict(action="pause", id=key, revision=row[0], day=str(day + timedelta(days=first)),
                                  through=str(day + timedelta(days=last))), self.phone, self.now)

    def task(self, title, **fields):
        with automations.connection(transaction=True) as db:
            return tasks.change(db, dict(action="task", title=title, **fields), self.phone, self.now)

    def homework(self, title, due, minutes=None, course="MATH 2810"):
        self.assignments.append({"id": len(self.assignments) + 1, "title": title, "course": course, "done": False,
                                 "due": self.at(due).isoformat(), "estimateMinutes": minutes})

    def place(self, transition, minutes=30):
        from app import planning
        planning.location_db().close()
        with automations.connection(transaction=True) as db:
            db.execute("""INSERT INTO place_reports(device,place,transition,observed,changed) VALUES(?,'home',?,?,1)""",
                       (self.phone.id, transition, self.now - minutes * 60))

    async def facts(self, kind):
        return await evidence.gather(self.phone, kind, self.now, self.sources)


def class_day(w):
    w.event("Linear Algebra", "09:00", "10:00")
    w.event("Physics lab", "13:00", "14:30")


def on_track(w):
    class_day(w)
    w.goal("Gym", 4, done=(1, 2), source="gym")
    w.homework("Problem set 7", "3 23:59", 90)


def gym_at_risk(w):
    class_day(w)
    w.goal("Gym", 4, done=(3,), source="gym")


def conflict(w):
    class_day(w)
    w.event("Dentist", "13:30", "14:15")


def tight_deadline(w):
    w.event("Linear Algebra", "09:00", "12:00")
    w.event("Work shift", "12:30", "20:00")
    w.homework("Lab report", "21:30", 180, "PHYS 1240")


def habit_done(w):
    class_day(w)
    w.goal("Gym", 3, done=(1, 2, 3), source="gym")
    w.goal("Read", 20, metric="duration", cadence="day", done=(0,), amount=30)


def excused_travel(w):
    w.event("Family trip", "00:00", "+3 00:00".replace("+", ""), all_day=True)
    w.pause(w.goal("Gym", 4, done=(), source="gym"), -1, 6)


def calendar_down(w):
    w.offline.update(("calendar", "homework", "gym"))
    w.goal("Gym", 4, done=(1, 2), source="gym")


def semester_break(w):
    w.goal("Guitar", 60, metric="duration", done=(1,), amount=60)


def free_saturday(w):
    w.goal("Gym", 4, done=(1, 2, 4), source="gym")
    w.event("Dinner with Sam", "18:00", "20:00")


def full_saturday(w):
    w.event("Volunteer day", "08:00", "20:30")
    w.goal("Gym", 4, done=(1, 2, 4), source="gym")


def weekend_away(w):
    w.event("Drive to the lake", "09:00", "13:00")
    w.event("Lake house weekend", "13:00", "1 16:00")


def clear_evening(w):
    class_day(w)
    w.event("Gym", "16:00", "17:15")
    w.event("Study group", "18:00", "20:00")
    w.goal("Gym", 4, done=(0, 2, 3), source="gym")


def unclear_evening(w):
    class_day(w)
    w.event("Gym", "16:00", "17:15")
    w.goal("Gym", 4, done=(4, 5), source="gym")


def quiet_evening(w):
    class_day(w)
    w.event("Study group", "18:00", "20:00")
    w.goal("Gym", 2, done=(1, 2), source="gym")


# name: (kind, local start, zone, build, acceptable actions, why)
SCENARIOS = {
    "on track morning": ("morning", "2026-02-11T08:00", HOME, on_track, {"quiet"}, "Goals on pace, day workable"),
    "goal at risk": ("morning", "2026-02-13T08:00", HOME, gym_at_risk, {"invite"}, "Three visits left, three days left"),
    "calendar conflict": ("morning", "2026-02-11T08:00", HOME, conflict, {"invite"}, "Lab overlaps dentist"),
    "deadline does not fit": ("morning", "2026-02-11T08:00", HOME, tight_deadline, {"invite"}, "180 min, 90 free"),
    "habits complete": ("morning", "2026-02-12T08:00", HOME, habit_done, {"quiet"}, "Every goal met"),
    "paused for travel": ("morning", "2026-03-10T08:00", "America/New_York", excused_travel, {"quiet"}, "Goal excused"),
    "sources offline": ("morning", "2026-02-11T08:00", HOME, calendar_down, {"quiet"}, "Unknown is not a problem"),
    "semester break": ("morning", "2026-12-28T08:00", HOME, semester_break, {"quiet"}, "Nothing scheduled or at risk"),
    "daylight saving day": ("morning", "2026-03-08T08:00", HOME, on_track, {"quiet"}, "Short day, on track"),
    "free Saturday": ("weekly", "2026-02-14T10:00", HOME, free_saturday, {"invite", "later"}, "Free until dinner"),
    "full Saturday": ("weekly", "2026-02-14T10:00", HOME, full_saturday, {"later"}, "Move to Sunday"),
    "weekend away": ("weekly", "2026-02-14T10:00", HOME, weekend_away, {"later"}, "Home Sunday afternoon"),
    "clear evening": ("evening", "2026-02-12T23:00", HOME, clear_evening, {"quiet"}, "Workout recorded"),
    "unconfirmed plan": ("evening", "2026-02-13T23:00", HOME, unclear_evening, {"invite"}, "Planned gym has no record"),
    "ordinary free time": ("evening", "2026-02-12T23:00", HOME, quiet_evening, {"quiet"}, "Open hours are normal"),
}


def expires(world, kind):
    if kind == "weekly":
        return passes.window("weekly", world.moment.date(), world.zone, passes.nova_config.load())[1].timestamp()
    return world.now + 14400


async def evaluate(name, provider=None):
    """Return the validated decision, its facts and whether a reviewer would accept it."""
    kind, start, zone, build, accept, why = SCENARIOS[name]
    world = World(start, zone)
    build(world)
    facts = await world.facts(kind)
    decision = await passes.decide(kind, facts, world.now, expires(world, kind), may_wait=True, provider=provider)
    return {"scenario": name, "fixture": VERSION, "kind": kind, "expected": sorted(accept), "why": why,
            "decision": json.loads(decision.model_dump_json()), "ok": decision.action in accept,
            "flags": facts["flags"], "input": evidence.fingerprint(facts)}
