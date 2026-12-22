"""Personal work, scheduled reminders and completion share the event transaction."""

from datetime import datetime
from uuid import uuid4

from . import automations, goals, notifications, schedule


def change(db, args, device, now):
    action = args["action"]
    key = args.get("id") or uuid4().hex
    if action == "task":
        db.execute(
            "INSERT INTO tasks(id,title,status,revision) VALUES(?,?,'open',0)",
            (key, args["title"]),
        )
    row = db.execute("SELECT * FROM tasks WHERE id=?", (key,)).fetchone()
    if not row or (action != "task" and args["revision"] != row["revision"]):
        raise ValueError("Task changed. Refresh first.")
    fields = dict(row)
    for field in ("title", "detail", "day", "deadline", "minutes", "priority"):
        if field in args:
            fields[field] = args[field]
    if fields["day"]:
        fields["day"] = goals.day(fields["day"])
    if fields["deadline"]:
        deadline = fields["deadline"]
        if len(deadline) == 10:
            fields["deadline"] = goals.day(deadline)
        elif not datetime.fromisoformat(deadline).tzinfo:
            raise ValueError("Include the deadline's timezone")
    if action == "backlog":
        fields["day"] = None
    if action in ("complete", "reopen"):
        fields["status"] = "done" if action == "complete" else "open"
        fields["completed"] = now if action == "complete" else None
    if action == "complete":
        notifications.schema(db)
        for event in db.execute(
            "SELECT event FROM reminder_links WHERE task=?", (key,)
        ):
            automations.cancel(db, reminder_id=event[0])
    if args.get("remind_at"):
        notifications.schema(db)
        if fields["status"] != "open" or not device.allows("nova.automations"):
            raise ValueError("Reminder access and an open task required")
        commitment = args.get("commitment")
        if commitment and (
            not device.allows("calendar.read")
            or not db.execute(
                "SELECT 1 FROM commitments WHERE id=? AND status='planned'",
                (commitment,),
            ).fetchone()
        ):
            raise ValueError("Choose a current calendar commitment")
        reminder = schedule.modify(
            db,
            {
                "action": "event",
                "title": fields["title"][:100],
                "body": fields["title"],
                "at": args["remind_at"],
            },
            device.id,
            now,
        )
        db.execute(
            "INSERT INTO reminder_links(event,task,commitment) VALUES(?,?,?)",
            (reminder["id"], key, commitment),
        )
    db.execute(
        """UPDATE tasks SET title=:title,detail=:detail,day=:day,deadline=:deadline,
        minutes=:minutes,priority=:priority,status=:status,completed=:completed,
        revision=revision+1 WHERE id=:id""",
        fields,
    )
    return dict(db.execute("SELECT * FROM tasks WHERE id=?", (key,)).fetchone())
