"""Offline migration and reverse export. Legacy sources are never modified."""
from contextlib import closing
import json
from pathlib import Path
from datetime import datetime

from . import automations, context_files, knowledge, migrations, observations, store


def records():
    path = store.data_dir() / observations.PATH
    seen = set()
    if path.exists():
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if (not record["id"] or record["id"] in seen or record["kind"] not in observations.KINDS
                        or not isinstance(record["source"], dict) or not record["text"].strip()
                        or not all(isinstance(t, str) for t in record.get("topics", []))):
                    raise ValueError()
                datetime.fromisoformat(record["ts"])
                seen.add(record["id"])
            except (TypeError, KeyError, ValueError, AttributeError):
                raise ValueError(f"Invalid observation at line {number}") from None
            yield record


def inventory():
    root = store.data_dir()
    if migrations.active():
        with closing(store.connect("conversations.db", readonly=True)) as memory, closing(
                store.connect("events.db", readonly=True)) as events:
            return {"observations": memory.execute("SELECT count(*) FROM memories").fetchone()[0],
                    "rules": len(automations.load(events)),
                    "versions": memory.execute("SELECT count(*) FROM projection_revisions").fetchone()[0]}
    return {"observations": sum(1 for _ in records()), "rules": len(automations.read_file()),
            "versions": len(list(root.glob("history/context-versions/*/*.md")))}


def import_into(name, db):
    root = store.data_dir()
    if name == "events.db":
        rules = automations.read_file()
        consumed = {r[0] for r in db.execute("SELECT id FROM consumed_automations")}
        for key, rule in rules.items():
            db.execute("INSERT INTO automation_sources VALUES(?,?)",
                       (key, migrations.checksum(json.dumps(rule, sort_keys=True))))
            automations.save(db, key, rule, "consumed" if key in consumed else "active")
        return
    for kind in ("profile", "user_model"):
        source = root / context_files.FILES[kind]["path"]
        files = sorted((root / "history/context-versions" / kind).glob("*.md"))
        if not source.exists():
            if files or (root / "context/persona.md").exists():
                raise ValueError(f"Missing current {kind}")
            source = context_files.SEED_DIR / (kind + ".md")
        for path in files + [source]:
            text = path.read_text()
            if not text.strip():
                raise ValueError(f"Empty {kind} projection")
            ref = str(path.relative_to(root)) if path.is_relative_to(root) else "seed/" + path.name
            db.execute("INSERT INTO import_records VALUES(?,?)", (ref, migrations.checksum(text)))
            knowledge.projection(db, kind, text, ref)
    for record in records():
        knowledge.put(db, record)
        db.execute("INSERT INTO import_records VALUES(?,?)",
                   ("observation:" + record["id"], migrations.checksum(json.dumps(record, sort_keys=True))))
    db.execute("""INSERT INTO memory_outcomes SELECT id, memory_status FROM sessions
               WHERE memory_status IN ('failed','skipped')""")


def export(output: Path):
    if any((p / ".git/HEAD").is_file() or (p / ".git").is_file() for p in output.parents):
        raise ValueError("Export outside the repository")
    output.mkdir(mode=0o700)
    (output / "context").mkdir()
    (output / "history").mkdir()
    with closing(store.connect("conversations.db", readonly=True)) as db:
        for row in db.execute("SELECT * FROM projections"):
            (output / context_files.FILES[row["kind"]]["path"]).write_text(row["content"])
        for row in db.execute("SELECT * FROM projection_revisions"):
            directory = output / "history/context-versions" / row["kind"]
            directory.mkdir(parents=True, exist_ok=True)
            (directory / f"{row['revision']:012}.md").write_text(row["content"])
        with (output / observations.PATH).open("w") as stream:
            for row in db.execute("SELECT record FROM memories ORDER BY rowid"):
                stream.write(row[0] + "\n")
    with closing(store.connect("events.db", readonly=True)) as db:
        (output / automations.PATH).write_text(automations.render(automations.load(db)))
