"""Exercise the migration safeguard against disposable state only."""
from contextlib import closing
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("nova-backup.py")
backup = runpy.run_path(str(SCRIPT))


class BackupTest(unittest.TestCase):
    def test_wal_restore_and_missing_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, saved, restored = (root / name for name in ("source", "saved", "restored"))
            for name in ("auth", "context", "history", "logs"):
                (source / name).mkdir(parents=True)
            for name in backup["FILES"]:
                (source / name).write_text("fixture")
            for name, tables in backup["DATABASES"].items():
                with closing(sqlite3.connect(source / name)) as db:
                    for table in tables:
                        db.execute(f"CREATE TABLE {table}(id INTEGER)")
            with closing(sqlite3.connect(source / "events.db")) as live:
                live.execute("PRAGMA journal_mode=WAL")
                live.execute("INSERT INTO events VALUES(1)")
                live.commit()
                backup["snapshot"](source, saved)
                live.execute("DELETE FROM events")
                live.commit()
            backup["rehearse"](saved, restored)
            with closing(sqlite3.connect(restored / "events.db")) as db:
                self.assertEqual(db.execute("SELECT id FROM events").fetchall(), [(1,)])
                db.execute("DROP TABLE events")
            with self.assertRaises(ValueError):
                backup["validate"](restored / "events.db", ("events",))
            with self.assertRaises(FileExistsError):
                backup["snapshot"](source, saved)

            output = root / "retained"
            command = [sys.executable, str(SCRIPT), "--source", str(source),
                       "--databases-only", "--output", str(output)]
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
            self.assertEqual(output.stat().st_mode & 0o777, 0o700)
            files = {str(p.relative_to(output)) for p in output.rglob("*") if p.is_file()}
            self.assertEqual(files, set(backup["DATABASES"]))
            for name in files:
                self.assertEqual((output / name).stat().st_mode & 0o777, 0o600)
            repo = root / "checkout"
            (repo / ".git").mkdir(parents=True)
            (repo / ".git/HEAD").touch()
            worktree = root / "worktree"
            worktree.mkdir()
            (worktree / ".git").touch()
            for invalid in (output, source / "nested", repo / "copy", worktree / "copy"):
                result = subprocess.run(command[:-1] + [str(invalid)], capture_output=True)
                self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
