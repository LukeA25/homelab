"""Create a verified, private SQLite snapshot while the journal is running."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import tempfile


def snapshot(source, directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with tempfile.NamedTemporaryFile(dir=directory, prefix=f".gym-{stamp}-", suffix=".tmp",
                                     delete=False) as staging:
        temporary = Path(staging.name)
    destination = directory / (temporary.stem[1:] + ".sqlite")
    try:
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as journal:
            with closing(sqlite3.connect(temporary)) as copy:
                journal.backup(copy, pages=256)
                copy.execute("pragma journal_mode=delete")
                if copy.execute("pragma integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("SQLite integrity check failed")
                copy.execute("select revision, id, payload from events limit 1").fetchone()
                copy.execute("select period, report from reviews limit 1").fetchone()
        os.link(temporary, destination)
        return destination
    finally:
        temporary.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(os.getenv("GYM_DB", "/tmp/gym-dev.db")))
    parser.add_argument("--directory", required=True, type=Path)
    args = parser.parse_args()
    print(snapshot(args.source, args.directory))
