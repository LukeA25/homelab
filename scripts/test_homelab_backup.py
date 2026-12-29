"""Exercise the nightly backup with disposable data. No containers, keys or real files."""
from contextlib import closing
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import runpy
import sqlite3

import pytest

backup = runpy.run_path(str(Path(__file__).with_name("homelab-backup.py")))


def tree(root):
    app = root / "appdata/demo"
    app.mkdir(parents=True)
    (root / "appdata/jellyfin/cache").mkdir(parents=True)
    (root / "appdata/jellyfin/cache/big").write_text("skip")
    (app / "settings.yaml").write_text("color: mint")
    (app / "note-wal").write_text("an ordinary file")
    (app / "link").symlink_to("settings.yaml")
    db = sqlite3.connect(app / "demo.db")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE sets(reps)")
    db.executemany("INSERT INTO sets VALUES(?)", [(n,) for n in range(50)])
    db.commit()
    return db  # Left open, so rows are still in the write-ahead log.


def test_round_trip_includes_unflushed_rows(tmp_path):
    with closing(tree(tmp_path / "live")):
        stream = io.BytesIO()
        backup["snapshot"](tmp_path / "live", stream)
    stream.seek(0)
    out = tmp_path / "out"
    out.mkdir()
    backup["extract"](stream, out)
    assert backup["verify"](out) == {"files": 3, "databases": 1, "apps": 1, "rows": 50}
    assert (out / "appdata/demo/link").readlink() == Path("settings.yaml")
    names = {p.name for p in out.rglob("*")}
    assert "big" not in names and "demo.db-wal" not in names and "note-wal" in names


def test_idle_database_in_a_read_only_folder(tmp_path):
    folder = tmp_path / "idle"
    folder.mkdir()
    with closing(tree(tmp_path / "live")) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    source = tmp_path / "live/appdata/demo/demo.db"
    assert not source.with_name("demo.db-wal").exists()
    source.parent.chmod(0o500)
    try:
        backup["copy_database"](source, folder / "copy.db")
    finally:
        source.parent.chmod(0o700)
    assert backup["counts"](folder / "copy.db") == {"sets": 50}


def test_log_left_behind_by_a_crash(tmp_path):
    folder = tmp_path / "crashed"
    folder.mkdir()
    with closing(tree(tmp_path / "live")):
        for name in ("demo.db", "demo.db-wal"):  # The index file is lost in a crash.
            (folder / name).write_bytes((tmp_path / "live/appdata/demo" / name).read_bytes())
    folder.chmod(0o500)
    try:
        backup["copy_database"](folder / "demo.db", tmp_path / "copy.db")
    finally:
        folder.chmod(0o700)
    assert backup["counts"](tmp_path / "copy.db") == {"sets": 50}


@pytest.mark.parametrize("damage", ["file", "rows", "missing"])
def test_damage_is_caught(tmp_path, damage):
    with closing(tree(tmp_path / "live")):
        stream = io.BytesIO()
        backup["snapshot"](tmp_path / "live", stream)
    stream.seek(0)
    out = tmp_path / "out"
    out.mkdir()
    backup["extract"](stream, out)
    if damage == "file":
        (out / "appdata/demo/settings.yaml").write_text("color: coral")
    elif damage == "missing":
        (out / "appdata/demo/settings.yaml").unlink()
    else:
        manifest = json.loads((out / "MANIFEST.json").read_text())
        manifest["appdata/demo/demo.db"]["tables"]["sets"] = 51
        (out / "MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises((ValueError, FileNotFoundError)):
        backup["verify"](out)


def test_old_copies_thin_out():
    start = datetime(2026, 1, 1, 9, 30)
    names, kept = [], []
    for day in range(500):
        name = f"homelab-{start + timedelta(days=day):%Y%m%dT%H%M%SZ}.tar.gpg"
        kept.append(name)
        gone = backup["surplus"]([*kept, "someone-elses-file.gpg", ".lock"])
        assert name not in gone and all(n.startswith("homelab-") for n in gone)
        kept = [n for n in kept if n not in gone]
    assert 14 <= len(kept) <= 34
    dates = [datetime.strptime(n[8:24], "%Y%m%dT%H%M%SZ") for n in kept]
    assert (dates[-1] - dates[0]).days > 300 and all((b - a).days == 1 for a, b in zip(dates[-14:], dates[-13:]))
