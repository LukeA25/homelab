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


def test_changed_inputs_block_resume(monkeypatch):
    original = legacy.import_into
    def interrupt(name, db):
        if name == "events.db":
            raise InterruptedError()
        original(name, db)
    monkeypatch.setattr(legacy, "import_into", interrupt)
    with pytest.raises(InterruptedError):
        migrations.apply()
    store.path("context/profile.md").write_text("changed under migration")
    monkeypatch.setattr(legacy, "import_into", original)
    with pytest.raises(RuntimeError, match="inputs changed"):
        migrations.apply()


def test_migrated_memory_processing_and_reconnect(monkeypatch):
    import asyncio
    from app import bootstrap, context_files, devices, engine, jobs, sessions, observations
    migrations.apply()
    phone, _ = devices.enroll("owner", ["*"])
    other, _ = devices.enroll("other", ["nova.voice"])
    session = sessions.create("live", phone.id)
    sessions.add_turn(session, "user", "fixture")
    sessions.end(session, "closed")
    jobs.memory_sync()
    start = jobs.snapshot(phone)
    assert start["jobs"][0]["status"] == "queued"
    context_files.rewrite("profile", "private profile", reason="fixture", evidence=None)

    async def respond(text):
        jobs.memory_sync()
        assert jobs.snapshot(phone)["jobs"][0]["status"] == "running"
        assert "Conversation memory (running)" in bootstrap.briefing(phone)
        return {"summary": "private summary", "user_model": "private model",
                "observations": [{"text": "fixture", "kind": "statement"}]}
    monkeypatch.setattr(engine, "call_model", respond)
    assert asyncio.run(engine.run_once())
    jobs.memory_sync()
    assert not asyncio.run(engine.run_once())
    assert [r["status"] for _, r in jobs.replay(phone, start["cursor"])] == ["running", "succeeded"]
    assert jobs.snapshot(other)["jobs"] == []
    assert "private" not in bootstrap.briefing(other) + bootstrap.live_voice_instructions(other)
    assert "private profile" in bootstrap.live_voice_instructions(phone)
    assert observations.recent()[0]["source"]["session"] == session
    with store.connect("conversations.db") as db:
        assert db.execute("SELECT outcome FROM memory_outcomes").fetchone()[0] == "updated"
    assert sessions.get(session)["summary"] == "private summary"


def test_migrated_memory_rolls_back_on_failed_rewrite(monkeypatch):
    import asyncio
    from app import engine, sessions, observations
    migrations.apply()
    session = sessions.create("live", "phone")
    sessions.add_turn(session, "user", "fixture")
    sessions.end(session, "closed")
    async def respond(text):
        return {"user_model": "X" * 20000, "observations": [{"kind": "outcome", "text": "lost"}]}
    monkeypatch.setattr(engine, "call_model", respond)
    asyncio.run(engine.run_once())
    assert not observations.recent()
    assert sessions.get(session)["memory_status"] == "pending"


def test_upgrade_phase_one_without_reimport(before_schema7):
    from app import automations
    from types import SimpleNamespace
    migrations.apply()
    key = automations.change_rule(dict(action="add", instruction="Preserve"), SimpleNamespace(user_text="test"))["id"]
    before_schema7()
    with store.connect("events.db") as db:
        remove_planning_schema(db)
        db.execute("DROP TABLE push_primary")
        db.execute("DELETE FROM schema_migrations WHERE version=2")
    migrations.marker().write_text('{"version":1,"state":"active"}')
    with pytest.raises(RuntimeError):
        migrations.startup()
    migrations.apply()
    migrations.apply()
    migrations.verify()
    assert automations.read()[key]["instruction"] == "Preserve"


def remove_planning_schema(db):
    from app import schema4, schema5
    import re
    for name, sql in schema5.SQL.items():
        with store.connect(name) as conn:
            for table in reversed(re.findall(r"CREATE TABLE (\w+)", sql)):
                conn.execute(f"DROP TABLE {table}")
            if name == "nova.db":
                conn.execute("DROP TABLE voice_steps")
                conn.execute("DROP TABLE voice_work")
            conn.execute("DELETE FROM schema_migrations WHERE version>=5")
    for table in reversed(re.findall(r"CREATE TABLE (\w+)", schema4.SQL)):
        db.execute(f"DROP TABLE {table}")
    db.execute("DELETE FROM schema_migrations WHERE version=4")


def test_resume_planning_upgrade(monkeypatch, before_schema7):
    migrations.apply()
    before_schema7()
    with store.connect("events.db") as db:
        remove_planning_schema(db)
    migrations.marker().write_text('{"version":3,"state":"active"}')
    original = migrations.upgrade_planning
    def interrupted(db):
        original(db)
        raise InterruptedError
    monkeypatch.setattr(migrations, "upgrade_planning", interrupted)
    with pytest.raises(InterruptedError):
        migrations.apply()
    monkeypatch.setattr(migrations, "upgrade_planning", original)
    migrations.apply()
    migrations.apply()
    migrations.verify()


def test_v6_to_v7_resumes_and_keeps_records(monkeypatch, before_schema7):
    from app import automations, sessions
    migrations.apply()
    session = sessions.create("text", "phone")
    sessions.add_turn(session, "user", "keep this")
    with automations.connection() as db:
        db.execute("INSERT INTO automation_plans VALUES('2026-12-28','Gym at five',1)")
    before_schema7()
    migrations.marker().write_text('{"version":6,"state":"active"}')
    with pytest.raises(RuntimeError):
        migrations.startup()
    original = migrations.upgrade_passes

    def interrupt(db, name):
        original(db, name)
        if name == "conversations.db":
            raise InterruptedError

    monkeypatch.setattr(migrations, "upgrade_passes", interrupt)
    with pytest.raises(InterruptedError):
        migrations.apply()
    with pytest.raises(RuntimeError):
        migrations.startup()
    monkeypatch.setattr(migrations, "upgrade_passes", original)
    migrations.apply()
    migrations.apply()
    migrations.verify()
    assert sessions.turns(session)[0]["text"] == "keep this"
    with automations.connection() as db:
        assert db.execute("SELECT instruction FROM automation_plans").fetchone()[0] == "Gym at five"
