import tempfile
import unittest
import uuid

import reviews
import server
import session_maintenance


class SessionMaintenanceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = folder.name + "/journal.sqlite"
        server.DB = self.db
        server.initialize()

    def _append(self, event, revision):
        self.assertEqual(server.append(event, revision)[0], 201)

    def test_merge_wednesday_pair(self):
        primary = str(uuid.uuid4())
        secondary = str(uuid.uuid4())
        import datetime as dt

        local = dt.datetime(2025, 12, 3, 18, 0, tzinfo=session_maintenance.ZONE)
        later = local + dt.timedelta(hours=2)
        events = [
            {
                "id": primary,
                "session": primary,
                "kind": "start",
                "at": int(local.timestamp() * 1000),
                "routine": "Push",
                "deadline": int(local.timestamp() * 1000) + 3_600_000,
                "plan": [["Barbell Bench Press", "2 × 5"]],
            },
            {
                "id": str(uuid.uuid4()),
                "session": primary,
                "kind": "set",
                "at": int(local.timestamp() * 1000) + 60_000,
                "exercise": "Barbell Bench Press",
                "load": 135,
                "reps": 5,
                "warm": False,
                "side": "Both",
            },
            {
                "id": str(uuid.uuid4()),
                "session": primary,
                "kind": "finish",
                "at": int(local.timestamp() * 1000) + 3_600_000,
            },
            {
                "id": secondary,
                "session": secondary,
                "kind": "start",
                "at": int(later.timestamp() * 1000),
                "routine": "Push",
                "deadline": int(later.timestamp() * 1000) + 3_600_000,
                "plan": [["Overhead Press", "2 × 8"]],
            },
            {
                "id": str(uuid.uuid4()),
                "session": secondary,
                "kind": "set",
                "at": int(later.timestamp() * 1000) + 60_000,
                "exercise": "Overhead Press",
                "load": 95,
                "reps": 8,
                "warm": False,
                "side": "Both",
            },
            {
                "id": str(uuid.uuid4()),
                "session": secondary,
                "kind": "finish",
                "at": int(later.timestamp() * 1000) + 3_600_000,
            },
        ]
        for revision, event in enumerate(events):
            if event["kind"] == "set":
                event.setdefault("failed", False)
            self._append(event, revision)

        sessions = session_maintenance.finished_sessions(reviews.read_events(__import__("sqlite3").connect(self.db)))
        pairs = session_maintenance.wednesday_duplicate_pairs(
            sessions, lookback_days=500
        )
        self.assertEqual(len(pairs), 1)
        result = session_maintenance.merge_pair(self.db, primary, secondary)
        merged = reviews.read_events(__import__("sqlite3").connect(self.db))
        self.assertEqual(len(session_maintenance._session_sets(merged, primary)), 2)
        self.assertEqual(len([e for e in merged if e.get("session") == secondary]), 0)
        self.assertFalse(result.get("dry_run", True))
        self.assertEqual(result["merged_sets"], 2)


if __name__ == "__main__":
    unittest.main()