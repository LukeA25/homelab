"""Effective-dated goals and evidence, evaluated in the goal's own calendar."""

import json
from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from . import schedule


def day(value):
    return date.fromisoformat(value).isoformat()


def bounds(goal, on):
    if goal["cadence"] == "week":
        monday = on - timedelta(days=on.weekday())
        return monday, monday + timedelta(days=6)
    if goal["cadence"] == "day":
        return on, on
    return date.fromisoformat(goal["start"]), date.fromisoformat(
        goal["deadline"] or "9999-12-31"
    )


def progress(db, goal, on):
    first, last = bounds(goal, on)
    start = max(first.isoformat(), goal["start"])
    end = min(last.isoformat(), goal["deadline"] or "9999-12-31")
    version = db.execute(
        """SELECT target FROM goal_versions WHERE goal=? AND effective<=?
        ORDER BY effective DESC LIMIT 1""",
        (goal["id"], start),
    ).fetchone()
    paused = db.execute(
        "SELECT 1 FROM goal_pauses WHERE goal=? AND first<=? AND last>=?",
        (goal["id"], end, start),
    ).fetchone()
    totals = {"confirmed": 0, "tentative": 0}
    for entry in db.execute(
        """SELECT confidence,count(*) AS visits,sum(amount) AS amount
        FROM activities a JOIN activity_goals g ON a.id=g.activity
        WHERE g.goal=? AND day BETWEEN ? AND ? AND withdrawn=0 GROUP BY confidence""",
        (goal["id"], start, end),
    ):
        totals[entry["confidence"]] = (
            entry["visits"] if goal["metric"] == "frequency" else entry["amount"]
        )
    if goal["metric"] in ("boolean", "milestone"):
        totals = {key: min(1, value) for key, value in totals.items()}
    target = version[0] if version and start <= end else None
    state = (
        "inactive"
        if target is None
        else "excused"
        if paused
        else (
            "met"
            if totals["confirmed"] >= target
            else "in progress"
            if totals["confirmed"]
            else "unknown"
        )
    )
    return dict(goal, **totals, target=target, first=start, last=end, state=state)


def change(db, args, device, now):
    action = args["action"]
    key = args.get("id") or uuid4().hex
    if action == "goal":
        zone = schedule.zone_for(db)
        start = day(
            args.get("day") or datetime.fromtimestamp(now, zone).date().isoformat()
        )
        deadline = day(args["deadline"]) if args.get("deadline") else None
        if deadline and deadline < start:
            raise ValueError("Deadline precedes start")
        metric = args["metric"]
        unit = {
            "boolean": "check",
            "frequency": "visit",
            "duration": "minutes",
            "milestone": "milestone",
        }.get(metric)
        target = 1 if metric in ("boolean", "milestone") else args["target"]
        if metric == "frequency" and not float(target).is_integer():
            raise ValueError("Use a whole number of visits")
        source = args.get("source")
        if source and (
            source != "gym" or metric != "frequency" or not device.allows("gym.read")
        ):
            raise ValueError("Gym access and a frequency goal are required")
        db.execute(
            """INSERT INTO goals(id,title,metric,unit,cadence,zone,start,deadline,source,revision,intention)
            VALUES(?,?,?,?,?,?,?,?,?,1,?)""",
            (
                key,
                args["title"],
                metric,
                unit or args["unit"],
                args["cadence"],
                str(zone),
                start,
                deadline,
                source,
                args.get("detail"),
            ),
        )
        db.execute(
            "INSERT INTO goal_versions VALUES(?,?,?,?)", (key, start, target, device.id)
        )
        if source:
            db.execute(
                """INSERT OR IGNORE INTO activity_goals SELECT id,? FROM activities
                          WHERE source LIKE 'gym:%' AND day>=?""",
                (key, start),
            )
    else:
        goal = db.execute(
            "SELECT * FROM goals WHERE id=? AND archived=0", (key,)
        ).fetchone()
        if not goal or goal["revision"] != args["revision"]:
            raise ValueError("Goal changed. Refresh first.")
        today = datetime.fromtimestamp(now, ZoneInfo(goal["zone"])).date()
        if action == "pause":
            first, last = day(args["day"]), day(args["through"])
            if (
                first > last
                or db.execute(
                    "SELECT 1 FROM goal_pauses WHERE goal=? AND first<=? AND last>=?",
                    (key, last, first),
                ).fetchone()
            ):
                raise ValueError("Choose a valid non-overlapping pause")
            db.execute("INSERT INTO goal_pauses VALUES(?,?,?)", (key, first, last))
        elif action == "resume":
            db.execute(
                "DELETE FROM goal_pauses WHERE goal=? AND first>=?", (key, str(today))
            )
            db.execute(
                "UPDATE goal_pauses SET last=? WHERE goal=? AND last>=?",
                (str(today - timedelta(days=1)), key, str(today)),
            )
        elif action == "target":
            effective = date.fromisoformat(args["day"])
            if (
                effective <= today
                or effective != bounds(goal, effective)[0]
                or effective.isoformat() <= goal["start"]
            ):
                raise ValueError("Choose the start of a future period")
            if goal["metric"] in ("boolean", "milestone") or (
                goal["metric"] == "frequency" and not float(args["target"]).is_integer()
            ):
                raise ValueError("Invalid target for this goal")
            db.execute(
                """INSERT INTO goal_versions VALUES(?,?,?,?)
                ON CONFLICT(goal,effective) DO UPDATE SET target=excluded.target,origin=excluded.origin""",
                (key, str(effective), args["target"], device.id),
            )
        elif action == "archive":
            db.execute("UPDATE goals SET archived=1,source=NULL WHERE id=?", (key,))
        db.execute(
            "UPDATE goals SET revision=revision+1,title=coalesce(?,title) WHERE id=?",
            (args.get("title"), key),
        )
    return dict(db.execute("SELECT * FROM goals WHERE id=?", (key,)).fetchone())


def record(db, args, now):
    key = args.get("id") or uuid4().hex
    if args["action"] == "correct":
        prior = db.execute("SELECT * FROM activities WHERE id=?", (key,)).fetchone()
        if not prior or prior["revision"] != args["revision"]:
            raise ValueError("Activity changed. Refresh first.")
        db.execute(
            "INSERT INTO activity_corrections VALUES(?,?,?,?)",
            (key, prior["revision"], json.dumps(dict(prior)), now),
        )
        db.execute(
            """UPDATE activities SET amount=?, day=?, confidence=?, revision=revision+1 WHERE id=?""",
            (
                args.get("amount", prior["amount"]),
                day(args.get("day", prior["day"])),
                args.get("confidence", prior["confidence"]),
                key,
            ),
        )
    else:
        ids = set(args["goals"])
        linked = [
            db.execute(
                "SELECT * FROM goals WHERE id=? AND archived=0", (goal,)
            ).fetchone()
            for goal in ids
        ]
        if not linked or not all(linked) or len({g["unit"] for g in linked}) != 1:
            raise ValueError("Choose active goals with the same unit")
        goal = linked[0]
        when = day(
            args.get("day")
            or datetime.fromtimestamp(now, ZoneInfo(goal["zone"])).date().isoformat()
        )
        if goal["metric"] in ("quantity", "duration") and "amount" not in args:
            raise ValueError("Specify the amount completed")
        amount = args.get("amount", 1)
        if (
            any(g["metric"] in ("boolean", "milestone", "frequency") for g in linked)
            and amount != 1
        ):
            raise ValueError("Log one completed occurrence at a time")
        if any(g["source"] == "gym" for g in linked) and not args.get("separate"):
            matches = db.execute(
                """SELECT DISTINCT a.* FROM activities a JOIN activity_goals ag
                ON ag.activity=a.id JOIN goals g ON g.id=ag.goal
                WHERE g.source='gym' AND a.day=? AND a.withdrawn=0""",
                (when,),
            ).fetchall()
            if len(matches) > 1:
                raise ValueError(
                    "Which workout? Confirm the activity ID or specify a separate visit."
                )
            if matches:
                return dict(matches[0], already_recorded=True)
        db.execute(
            """INSERT INTO activities(id,title,day,amount,unit,confidence,revision,recorded)
                      VALUES(?,?,?,?,?,?,1,?)""",
            (
                key,
                args.get("title") or goal["title"],
                when,
                amount,
                goal["unit"],
                args.get("confidence", "confirmed"),
                now,
            ),
        )
        db.executemany(
            "INSERT INTO activity_goals VALUES(?,?)", [(key, g) for g in ids]
        )
    return dict(db.execute("SELECT * FROM activities WHERE id=?", (key,)).fetchone())
