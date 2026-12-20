import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent3_voice import coach_reply
from app.agent2.service import Agent2
from app.agent3.coach import Agent3
from app.database.connection import Store
from app.rag.embedding_service import EmbeddingService


class Agent3Tests(unittest.TestCase):
    def setUp(self):
        self.db = Store(":memory:")
        self.addCleanup(self.db.close)
        self.db.migrate()
        self.emb = EmbeddingService("mock", dimensions=128)
        self.a = self._make_user("one", "a")
        self.b = self._make_user("two", "b")
        self._complete_interview(self.a, self.b)
        self.room_id = self.a.rooms()[0]["roomId"]

    def _make_user(self, uid, sample):
        agent = Agent2(self.db, uid, self.emb)
        path = Path(__file__).parents[1] / "docs" / "agent2" / f"demo-{sample}.json"
        agent.ingest(json.loads(path.read_text()))
        agent.consent(True, True)
        return agent

    def _complete_interview(self, *users):
        for user in users:
            user.turn("open conversation")
            for answer in (
                "listening", "an apology", "daily texts", "same city",
                "protect solo time", "compromise", "talk it through",
                "consistent actions", "lifestyle pace", "shared views",
                "moderate", "yes",
            ):
                user.turn(answer)

    def test_room_includes_reveal_icebreaker_and_date_idea(self):
        room = self.a.rooms()[0]
        self.assertIn("Why you matched:", room["reveal"])
        self.assertTrue(room["icebreaker"])
        self.assertIn("Pune", room["dateIdea"])

    def test_coach_warmup_date_idea_and_leave(self):
        coach = Agent3(self.db, "one", self.emb)
        opening = coach.turn(self.room_id, "open conversation")
        self.assertIn("Why you matched:", opening)
        q1 = coach.turn(self.room_id, "warm up")
        self.assertIn("First warm-up", q1)
        q2 = coach.turn(self.room_id, "good coffee")
        self.assertIn("Second warm-up", q2)
        q3 = coach.turn(self.room_id, "a long walk")
        self.assertIn("Last warm-up", q3)
        done = coach.turn(self.room_id, "music and travel")
        self.assertIn("Warm-up complete", done)
        self.assertIn("Pune", coach.turn(self.room_id, "date idea"))
        self.assertIn("privately", coach.turn(self.room_id, "start talking"))

    def test_negative_feedback_closes_room_and_saves_memory(self):
        coach = Agent3(self.db, "one", self.emb)
        self.assertIn("great, okay, or not clicking", coach.turn(self.room_id, "check in"))
        self.assertIn("What felt off", coach.turn(self.room_id, "not clicking"))
        closing_msg = coach.turn(self.room_id, "communication pace felt off")
        self.assertIn("closed this room", closing_msg)
        self.assertEqual(self.a.rooms(), [])
        fb = self.db.one("SELECT sentiment, reason FROM match_feedback WHERE uid=? AND room_id=?", "one", self.room_id)
        self.assertEqual(fb, ("not_clicking", "communication pace felt off"))
        self.assertIn("not_clicking", str(self.a.context()["memories"]))

    def test_unauthorized_user_cannot_access_room(self):
        self._make_user("outsider", "b")
        coach = Agent3(self.db, "outsider", self.emb)
        with self.assertRaises(LookupError):
            coach.summary(self.room_id)

    def test_voice_coach_reply_reads_from_store(self):
        with tempfile.TemporaryDirectory() as folder:
            db_path = str(Path(folder) / "coach.db")
            with patch.dict(os.environ, AGENT2_DATABASE_URL=db_path, AGENT2_PROVIDER="mock"):
                db = Store(db_path)
                db.migrate()
                a = Agent2(db, "one", self.emb)
                b = Agent2(db, "two", self.emb)
                for uid, sample in ((a, "a"), (b, "b")):
                    path = Path(__file__).parents[1] / "docs" / "agent2" / f"demo-{sample}.json"
                    uid.ingest(json.loads(path.read_text()))
                    uid.consent(True, True)
                self._complete_interview(a, b)
                rid = a.rooms()[0]["roomId"]
                db.close()
                reply = coach_reply("one", rid, "date idea")
                self.assertIn("Pune", reply)
