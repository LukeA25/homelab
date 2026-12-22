import tempfile
import unittest
import uuid
from pathlib import Path

import server


class JournalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        server.DB = Path(folder.name) / "journal.sqlite"
        server.initialize()

    def test_merged_journal_uses_retained_count(self):
        import sqlite3
        from contextlib import closing
        first, second, third = [{"id":str(uuid.uuid4()),"kind":"weight","load":150} for _ in range(3)]
        server.append(first, 0)
        server.append(second, 1)
        with closing(sqlite3.connect(server.DB)) as db, db:
            db.execute("DELETE FROM events WHERE revision=1")
        self.assertEqual(server.append(third, 1), (201, 2))
        self.assertEqual(server.append(second, 0), (200, 1))
        self.assertEqual(server.append(third, 1), (200, 2))


    def test_recovery_rolls_back_invalid_tail(self):
        import sqlite3
        from contextlib import closing
        sid=str(uuid.uuid4())
        start={"kind":"start","session":sid,"id":sid}
        assert server.append_batch([start,dict(start,id=str(uuid.uuid4()))],0)[0]==422
        with closing(sqlite3.connect(server.DB)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0],0)

    def test_retry_after_restart(self):
        event = {"id": str(uuid.uuid4()), "kind": "weight","load":150}
        self.assertEqual(server.append(event, 0), (201, 1))
        server.initialize()
        self.assertEqual(server.append(event, 0), (200, 1))
        self.assertEqual(server.append(dict(event, kind="start"), 0)[0], 409)

    def test_stale_device_cannot_overwrite(self):
        server.append({"id": str(uuid.uuid4()),"kind":"weight","load":150}, 0)
        self.assertEqual(server.append({"id": str(uuid.uuid4()),"kind":"weight","load":150}, 0), (409, 1))

    def test_sunday_report_retry_and_delivery(self):
        import datetime as dt
        import sqlite3
        from contextlib import closing
        from unittest.mock import patch
        import reviews
        cutoff = dt.datetime(2026, 11, 29, 9, 45, tzinfo=reviews.ZONE)
        with patch.dict("os.environ", {"OPENAI_API_KEY":"", "GYM_OUTBOX_TOKEN":"fixture"}), patch.object(reviews,"post") as send:
            with patch.dict("os.environ", {"GYM_NOTIFY_FIRST_SUNDAY":cutoff.date().isoformat()}):
                reviews.service_tick(server.DB,cutoff-dt.timedelta(days=6))
                send.assert_not_called()
            reviews.service_tick(server.DB,cutoff)
            send.assert_not_called()
            with closing(sqlite3.connect(server.DB)) as db, db:
                self.assertEqual(db.execute("select count(*) from reviews where period='2026-11-29'").fetchone()[0],1)
            send.side_effect = [reviews.urllib.error.URLError(ConnectionRefusedError()), {"queued":True}]
            due = cutoff + dt.timedelta(minutes=15)
            with self.assertRaises(OSError):
                reviews.service_tick(server.DB,due)
            reviews.service_tick(server.DB,due)
            reviews.service_tick(server.DB,due)
            self.assertEqual(send.call_count,2)

    def test_review_recomputes_after_set_correction(self):
        import datetime as dt
        import reviews
        now = dt.datetime(2026, 11, 29, 9, 45, tzinfo=reviews.ZONE)
        base = {"at":int(now.timestamp()*1000)-1000,"session":"a"}
        events = [{**base,"kind":"start","plan":[["Barbell Bench Press","2 × 5–7"]]},
                  {**base,"kind":"set","exercise":"Barbell Bench Press","id":"s","warm":False,"load":185,"reps":3},
                  {**base,"kind":"finish"},
                  {**base,"kind":"correct","target":"s","load":185,"reps":5,"warm":False}]
        facts = reviews.metrics(events,now)
        self.assertEqual(facts["workouts"],1)
        self.assertAlmostEqual(facts["best_estimated_1rm_lb"]["Barbell Bench Press"],215.8333333)
        self.assertEqual(facts["coverage"]["Triceps"],{"direct":0,"indirect":1})
        self.assertEqual(reviews.metrics(events+[{**base,"kind":"undo","target":"s"}],now)["workouts"],0)

    def test_paused_writes_and_historical_corrections(self):
        sid=str(uuid.uuid4())
        def event(kind, **fields):
            return {"id":str(uuid.uuid4()),"session":sid,"kind":kind,"at":1,**fields}
        self.assertEqual(server.append(event("start",id=sid,plan=[["Back Squat","2 × 5"]]),0)[0],201)
        self.assertEqual(server.append(event("pause"),1)[0],201)
        working=event("set",exercise="Back Squat",load=135,reps=5,warm=False)
        self.assertEqual(server.append(working,2)[0],422)
        self.assertEqual(server.append(event("resume"),2)[0],201)
        self.assertEqual(server.append(working,3)[0],201)
        self.assertEqual(server.append(event("finish"),4)[0],201)
        self.assertEqual(server.append(event("correct",target=working["id"],load=140,reps=6,warm=False),5)[0],201)
        self.assertEqual(server.append(event("correct",target=sid,load=1,reps=1,warm=False),6)[0],422)

    def test_nova_read_requires_token_and_coach_rejects_unknown_proposal(self):
        import json
        from unittest.mock import patch
        import reviews
        handler = object.__new__(server.Handler)
        handler.path = "/api/nova/review"
        handler.headers = {}
        replies = []
        handler.reply = lambda status, body: replies.append((status,body))
        with patch.dict("os.environ", {"GYM_NOVA_TOKEN":"fixture"}):
            handler.do_GET()
            handler.headers["Authorization"]="Bearer fixture"
            handler.do_GET()
        self.assertEqual([code for code,_ in replies],[403,200])
        fake = {"answer":"Review the routine.","routine_proposal":{"name":"Push","plan":[["Unknown","3 × 5"]]},"citations":["5","999"]}
        result = {"choices":[{"message":{"content":json.dumps(fake)}}]}
        with patch.dict("os.environ",{"OPENAI_API_KEY":"fixture"}), patch.object(reviews,"post",return_value=result):
            reply=reviews.coach("Review",{"routines":reviews.RULES["templates"]})
        self.assertIsNone(reply["routine_proposal"])
        self.assertEqual(reply["citations"],["5"])

    def test_failed_single_is_logged_without_work_credit(self):
        import datetime as dt
        import reviews
        now = dt.datetime.now(reviews.ZONE)
        event = {"at":int(now.timestamp()*1000),"kind":"set","id":"s","session":"a",
                 "exercise":"Back Squat","reps":0,"warm":False,"load":185,"failed":True,"side":"Left"}
        self.assertTrue(server.valid(event))
        self.assertFalse(server.valid(dict(event,failed=False)))
        report = reviews.metrics([event,dict(event,kind="finish")],now)
        self.assertEqual(report["working_sets"],0)
        self.assertEqual(report["workouts"],0)
        self.assertEqual(report["best_estimated_1rm_lb"],{})

    def test_restore_active_session_and_retry_pending_set(self):
        import sqlite3
        from contextlib import closing
        session=str(uuid.uuid4())
        def event(kind, **values):
            return {"id":str(uuid.uuid4()),"session":session,"kind":kind,"at":1000,**values}
        start=event("start",id=session,deadline=3601000,plan=[["Back Squat","2 × 5"]],routine="Legs")
        working=event("set",exercise="Back Squat",load=135,reps=5,warm=False)
        for revision,item in enumerate([start,working,event("pause")]):
            self.assertEqual(server.append(item,revision)[0],201)
        restored=Path(server.DB).with_name("restored.sqlite")
        with closing(sqlite3.connect(server.DB)) as src, closing(sqlite3.connect(restored)) as dest:
            src.backup(dest)
        server.DB=restored
        server.initialize()
        self.assertEqual(server.append(working,1),(200,2))
        self.assertEqual(server.append(event("resume"),3),(201,4))
        self.assertEqual(server.append(event("finish"),4),(201,5))
        with closing(sqlite3.connect(restored)) as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchone()[0],"ok")
            events=server.reviews.read_events(db)
        self.assertEqual(events[0]["deadline"],3601000)
        self.assertEqual(sum(e["kind"]=="set" for e in events),1)
