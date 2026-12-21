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
