from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backup
import server


class SnapshotTest(unittest.TestCase):
    def test_snapshot_includes_committed_wal_and_stands_alone(self):
        with TemporaryDirectory() as root:
            source = Path(root) / "journal.sqlite"
            directory = Path(root) / "backups"
            with patch.object(server, "DB", source):
                server.initialize()
            with closing(sqlite3.connect(source)) as live:
                live.execute("pragma journal_mode=wal")
                live.execute("insert into events values(1,'fixture','{}')")
                live.commit()
                saved = backup.snapshot(source, directory)
                live.execute("delete from events")
                live.commit()
            with closing(sqlite3.connect(saved)) as restored:
                self.assertEqual(restored.execute("select id from events").fetchone(), ("fixture",))
                self.assertEqual(restored.execute("pragma journal_mode").fetchone(), ("delete",))
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(sqlite3.OperationalError):
                backup.snapshot(Path(root) / "missing.sqlite", directory)
            self.assertEqual(list(directory.iterdir()), [saved])
