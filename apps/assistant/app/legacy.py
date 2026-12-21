"""Legacy input inventory. Migration requires offline, consistent inputs."""
from . import store


def inventory():
    return {n: (store.data_dir() / n).stat().st_size for n in (
        "context/profile.md", "context/user-model.md", "history/observations.jsonl", "automations.md"
    ) if (store.data_dir() / n).exists()}


def import_into(name, db):
    if inventory():
        raise RuntimeError("Legacy data requires the domain import milestone")
