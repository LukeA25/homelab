"""Internal signals share the source transaction and cannot grant execution rights."""
from . import migrations
from .contracts import EventSignal, Principal


def record(db, device, source, occurrence, observed, received, **payload):
    if migrations.active():
        event = EventSignal(source=source, occurrence=occurrence, observed=observed, received=received,
                            principal=Principal(kind="device", id=device.id, scopes=device.scopes),
                            payload=payload)
        db.execute("INSERT OR IGNORE INTO event_signals VALUES(?,?,?,?,?)",
                   (source, occurrence, observed, received, event.model_dump_json()))
