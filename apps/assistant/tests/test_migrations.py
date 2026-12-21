import pytest
from app import migrations, store, legacy


def test_resume_after_partial_schema(monkeypatch):
    original = legacy.import_into
    def interrupt(*args):
        raise InterruptedError()
    monkeypatch.setattr(legacy, "import_into", interrupt)
    with pytest.raises(InterruptedError):
        migrations.apply()
    with pytest.raises(RuntimeError):
        migrations.startup()
    monkeypatch.setattr(legacy, "import_into", original)
    migrations.apply()
    migrations.apply()
    migrations.verify()
    with store.connect("nova.db") as db:
        db.execute("UPDATE schema_migrations SET digest='wrong'")
    with pytest.raises(RuntimeError):
        migrations.startup()


def test_populated_roundtrip(tmp_path):
    from app import automations, context_files, observations
    from types import SimpleNamespace
    ctx = SimpleNamespace(user_text="test")
    context_files.ensure_seeded()
    context_files.rewrite("profile", "original", reason="test", evidence=None)
    obs = observations.add("fixture", kind="statement", source={"test": True}, topics=["demo"])
    key = automations.change_rule(dict(action="add", instruction="test"), ctx)["id"]
    rules = automations.read()
    migrations.apply()
    migrations.apply()
    assert observations.recent() == [obs] and automations.read() == rules
    context_files.rewrite("profile", "new", reason="test", evidence=None)
    assert context_files.read("profile") == "new"
    assert store.path("context/profile.md").read_text().strip() == "original"
    automations.change_rule(dict(action="remove", id=key), ctx)
    assert automations.read() == {} and automations.read_file() == rules
    out = tmp_path.parent / (tmp_path.name + "-export")
    legacy.export(out)
    assert (out / "context/profile.md").read_text() == "new"
    assert obs["id"] in (out / observations.PATH).read_text()
    with store.connect("conversations.db") as db:
        assert db.execute("SELECT count(*) FROM memory_fts WHERE ref=?", (obs["id"],)).fetchone()[0] == 1


def test_broken_record_blocks_activation():
    store.path("history/observations.jsonl").write_text("bad")
    with pytest.raises(ValueError, match="line 1"):
        migrations.apply()
    with pytest.raises(RuntimeError):
        migrations.startup()


def test_memory_revision_conflict(monkeypatch):
    import asyncio
    from app import context_files, engine, sessions, observations
    migrations.apply()
    sid = sessions.create("live", "phone")
    sessions.add_turn(sid, "user", "test")
    sessions.end(sid, "closed")

    async def change(text):
        context_files.rewrite("profile", "newer", reason="test", evidence=None)
        return {"summary": "test", "observations": [{"text": "stale", "kind": "statement"}]}

    monkeypatch.setattr(engine, "call_model", change)
    asyncio.run(engine.run_once())
    assert sessions.get(sid)["memory_status"] == "pending"
    assert observations.recent() == [] and context_files.read("profile") == "newer"


def test_one_off_and_history():
    from datetime import date, datetime, timedelta, timezone
    from types import SimpleNamespace
    from app import automations, automation_planner
    ctx = SimpleNamespace(user_text="test")
    key = automations.change_rule(dict(action="add", instruction="test", kind="once"), ctx)["id"]
    migrations.apply()
    day = date.today()
    with automations.connection() as db:
        db.execute("INSERT INTO planner_runs VALUES(?, 'fp', 'running', 1, 0)", (day.isoformat(),))
    rules = automations.read()
    decision = dict(id=key, decision="schedule", title="test", body="test", mode="reminder",
                    due=datetime.now(timezone.utc)+timedelta(minutes=20))
    assert automation_planner.reconcile(day, "fp", 1, rules, None, [decision])
    assert not automations.read()
    assert not automation_planner.reconcile(day, "fp", 1, rules, None, [decision])
    with automations.connection() as db:
        assert db.execute("SELECT count(*) FROM personal_reminders").fetchone()[0] == 1
        assert db.execute("SELECT state FROM automation_rules").fetchone()[0] == "consumed"
