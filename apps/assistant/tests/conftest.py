import pytest

from app import config


@pytest.fixture(autouse=True)
def nova_env(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ASSISTANT_DEVICE_TOKEN", "")
    monkeypatch.setenv("ALLOW_DEFAULT_LEGACY_TOKEN", "")
    config.settings.cache_clear()
    yield tmp_path
    config.settings.cache_clear()


@pytest.fixture
def before_schema7():
    """Return the stores to the previous release so upgrade tests start from real history."""
    import re

    from app import schema7, store

    def drop():
        for name, sql in schema7.SQL.items():
            with store.connect(name) as db:
                for table in reversed(re.findall(r"CREATE TABLE (\w+)", sql)):
                    db.execute(f"DROP TABLE {table}")
                db.execute("DELETE FROM schema_migrations WHERE version=7")

    return drop
