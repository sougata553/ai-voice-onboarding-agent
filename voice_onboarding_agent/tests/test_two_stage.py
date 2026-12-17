import json
import unittest
from pathlib import Path
from app.database.connection import Store
from app.agent2.service import Agent2
from app.rag.embedding_service import EmbeddingService


class PairTests(unittest.TestCase):
    def setUp(self):
        self.db = Store(":memory:")
        self.addCleanup(self.db.close)
        self.db.migrate()
        self.db.migrate()
        self.a = self.new("one", "a")

    def new(self, uid, sample, **updates):
        agent = Agent2(self.db, uid, EmbeddingService("mock", dimensions=128))
        path = Path(__file__).parents[1] / "docs" / "agent2" / f"demo-{sample}.json"
        data = json.loads(path.read_text())
        data["profile"].update(updates)
        agent.ingest(data)
        agent.consent(True, True)
        return agent

    def answer(self, user, confirm=True, first="coffee"):
        self.assertIn("first date", user.turn("open conversation"))
        for value in (first, "music", "daily texts", "same city", "listening",
                      "playful banter", "quiet nights in", "a mix",
                      "relaxing beaches", "early bird"):
            reply = user.turn(value)
        self.assertIn("Shall I save", reply)
        return user.turn("yes") if confirm else reply

    def test_no_interview_until_mutually_eligible(self):
        self.assertIn("No preliminary", self.a.turn("open conversation"))
        self.new("incompatible", "b", preferredAgeMin=29)
        self.assertIn("No preliminary", self.a.turn("matches"))
        self.assertEqual(self.db.one("SELECT count(*) FROM interviews")[0], 0)

    def test_release_after_second_confirmation(self):
        b = self.new("two", "b")
        self.assertFalse(self.a.matches())
        self.assertIn("wait", self.answer(self.a))
        self.assertFalse(b.matches())
        self.assertNotIn("coffee", self.answer(b, False, "walk"))
        self.assertFalse(self.a.matches())
        self.assertFalse(self.db.one("SELECT 1 FROM recommendations"))
        self.assertIn("Both interviews", b.turn("yes"))
        self.assertEqual(self.db.one("SELECT count(*) FROM recommendations")[0], 2)
        self.assertEqual(self.a.matches()[0]["score"], b.matches()[0]["score"])
        detail = json.loads(self.db.one("SELECT details FROM compatibility WHERE uid='one'")[0])
        self.assertAlmostEqual(detail["final"], .7 * detail["preliminary"] + .3 * 9 / 10)
        b.consent(False, False)
        self.assertFalse(self.a.matches())
        self.assertFalse(self.db.one("SELECT 1 FROM interviews"))
        self.assertFalse(self.db.one("SELECT 1 FROM recommendations"))

    def test_pair_isolation_and_decline(self):
        b = self.new("two", "b")
        self.answer(self.a)
        c = self.new("three", "b")
        self.answer(c)
        self.assertFalse(self.a.matches())
        self.assertIn("first date", self.a.turn("resume"))
        self.a.turn("decline")
        self.answer(b)
        self.assertEqual(len(self.a.matches()), 1)
        self.assertFalse(c.matches())

    def test_pause_correction_and_ambiguity(self):
        self.new("two", "b")
        self.a.turn("open conversation")
        self.assertIn("first date", self.a.turn("not coffee"))
        self.a.turn("I would prefer coffee")
        self.a.turn("pause")
        self.assertIn("resume", self.a.turn("yes"))
        self.assertIn("music", self.a.turn("resume"))
        for word in ("skip", "calls", "same city", "space", "dry wit", "quiet nights in", "spontaneous",
                     "relaxing beaches", "early bird"):
            result = self.a.turn(word)
        self.assertIn("skipped", result)
        self.assertIn("first date", self.a.turn("change first date"))
        self.assertIn("first date: dinner", self.a.turn("dinner"))
        self.assertFalse(self.a.matches())

    def test_questions_follow_gaps(self):
        b = self.new("two", "b", location="Mumbai", relationshipValues="Trust", workout="Sometimes",
                     personalityType=["Kind", "Adventurous"], partnerLifestylePreferences="Early mornings")
        for user in (self.a, b):
            self.assertIn("long distance", user.turn("open conversation"))
            self.assertIn("weekends", user.turn("long distance"))
            for value in ("a mix", "music", "calls", "listening", "banter"):
                prompt = user.turn(value)
            self.assertIn("affection", prompt)
            self.assertIn("pace", user.turn("quality time"))

    def test_low_final_score_is_withheld(self):
        b = self.new("two", "b", personalityType=["Curious"], hobbies=["Art"], location="Delhi")
        for user, answers in [
            (self.a, ["same city", "coffee", "music", "calls", "space", "playful banter", "words", "a mix",
                      "a balance", "early bird"]),
            (b, ["long distance", "walk", "books", "daily texts", "advice", "dry wit", "quality time", "planning ahead",
                 "plenty of solo time", "night owl"]),
        ]:
            self.assertIn("distance", user.turn("resume"))
            for value in answers:
                review = user.turn(value)
            self.assertIn("Shall I save", review)
            result = user.turn("yes")
        self.assertIn("No final", result)
        self.assertFalse(self.a.matches())
        self.assertFalse(b.matches())

    def test_match_room_and_chat_after_final_match(self):
        b = self.new("two", "b")
        for user in (self.a, b):
            self.assertIn("first date", user.turn("open conversation"))
            for value in ("coffee", "music", "daily texts", "same city", "listening",
                          "playful banter", "quiet nights in", "a mix",
                          "relaxing beaches", "early bird", "yes"):
                reply = user.turn(value)
        self.assertIn("Match room", reply)
        rooms_a = self.a.rooms()
        rooms_b = b.rooms()
        self.assertEqual(len(rooms_a), 1)
        self.assertEqual(rooms_a[0]["roomId"], rooms_b[0]["roomId"])
        room_id = rooms_a[0]["roomId"]
        self.a.send_chat(room_id, "Hello!")
        b.send_chat(room_id, "Hi there!")
        self.assertEqual([m["body"] for m in self.a.chat_history(room_id)], ["Hello!", "Hi there!"])

    def test_relaxed_interview_matching(self):
        b = self.new("two", "b")
        self.assertIn("first date", b.turn("open conversation"))
        for reply in (
            "let's go with coffee",
            "maybe reading",
            "texting works for me",
            "option 1",
            "I think listening helps",
            "definitely banter",
            "quiet nights",
            "either",
            "beaches please",
            "I'm more of a morning person",
        ):
            out = b.turn(reply)
            self.assertNotIn("Please choose an option", out)
        self.assertIn("Shall I save", out)
