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

    def answer(self, user, confirm=True, first="listening"):
        self.assertIn("overwhelmed", user.turn("open conversation"))
        for value in (first, "an apology", "daily texts", "same city",
                      "protect solo time", "compromise",
                      "talk it through", "consistent actions", "lifestyle pace",
                      "shared views", "moderate"):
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
        self.assertNotIn("listening", self.answer(b, False, "space"))
        self.assertFalse(self.a.matches())
        self.assertFalse(self.db.one("SELECT 1 FROM recommendations"))
        self.assertIn("Both interviews", b.turn("yes"))
        self.assertEqual(self.db.one("SELECT count(*) FROM recommendations")[0], 2)
        self.assertEqual(self.a.matches()[0]["score"], b.matches()[0]["score"])
        detail = json.loads(self.db.one("SELECT details FROM compatibility WHERE uid='one'")[0])
        self.assertAlmostEqual(detail["final"], .7 * detail["preliminary"] + .3 * 10 / 11)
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
        self.assertIn("overwhelmed", self.a.turn("resume"))
        self.a.turn("decline")
        self.answer(b)
        self.assertEqual(len(self.a.matches()), 1)
        self.assertFalse(c.matches())

    def test_pause_correction_and_ambiguity(self):
        self.new("two", "b")
        self.a.turn("open conversation")
        self.assertIn("overwhelmed", self.a.turn("not listening"))
        self.a.turn("I would prefer listening")
        self.a.turn("pause")
        self.assertIn("resume", self.a.turn("yes"))
        self.assertIn("feel heard", self.a.turn("resume"))
        for word in ("skip", "calls", "same city", "protect solo time", "compromise",
                     "talk it through", "consistent actions", "lifestyle pace", "skip"):
            result = self.a.turn(word)
        self.assertIn("skipped", result)
        self.assertIn("overwhelmed", self.a.turn("change support"))
        self.assertIn("support: advice", self.a.turn("advice"))
        self.assertFalse(self.a.matches())

    def test_questions_follow_gaps(self):
        b = self.new("two", "b", location="Mumbai", relationshipValues="Trust", workout="Sometimes",
                     personalityType=["Kind", "Adventurous"], partnerLifestylePreferences="Early mornings")
        for user in (self.a, b):
            self.assertIn("long distance", user.turn("open conversation"))
            self.assertIn("trust", user.turn("long distance"))
            self.assertIn("time alone", user.turn("space"))
            self.assertIn("living apart", user.turn("an apology"))
            self.assertIn("You chose calls", user.turn("calls"))

    def test_every_eligible_user_is_invited_once(self):
        for i in range(7):
            self.new("candidate" + str(i), "b")
        self.a.consent(True, True)
        self.assertEqual(self.db.one("SELECT count(*) FROM interviews WHERE state='queued'")[0], 14)
        self.assertIn("Another preliminary", self.answer(self.a))
        self.assertEqual(self.db.one("SELECT count(*) FROM interviews WHERE state='asking'")[0], 1)

    def test_voice_selects_strongest_confirmed_pair(self):
        b = self.new("two", "b")
        c = self.new("three", "b")
        self.answer(b, first="space")
        self.answer(c)
        self.assertIn("Another preliminary", self.answer(self.a))
        for answer in ("listening", "an apology", "daily texts", "same city",
                       "protect solo time", "compromise",
                       "talk it through", "consistent actions", "lifestyle pace",
                       "shared views", "moderate", "yes"):
            line = self.a.turn(answer)
        best, second = self.a.matches()
        self.assertGreater(best["score"], second["score"])
        self.assertIn(best["roomId"], line)
        self.assertNotIn(second["roomId"], line)
        self.assertEqual(best["roomId"], c.matches()[0]["roomId"])

    def test_skip_politics_and_do_not_infer_outlook(self):
        self.new("two", "b")
        self.answer(self.a, False)
        self.a.turn("change political fit")
        self.a.turn("shared views")
        self.assertIn("Please choose", self.a.turn("my friend is conservative"))
        self.a.turn("change political fit")
        review = self.a.turn("skip")
        self.assertIn("politics: skipped", review)
        self.assertNotIn("moderate", review)

    def test_low_final_score_is_withheld(self):
        b = self.new("two", "b", personalityType=["Curious"], hobbies=["Art"], location="Delhi")
        for user, answers in [
            (self.a, ["same city", "space", "an apology", "calls", "protect solo time",
                      "family approval", "process alone", "slowly over time", "career ambitions",
                      "shared views", "moderate"]),
            (b, ["long distance", "advice", "changed behavior", "daily texts", "include them more",
                 "compromise", "lean in for reassurance", "deep conversations", "family plans",
                 "welcome debate", "progressive"]),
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
            self.assertIn("overwhelmed", user.turn("open conversation"))
            for value in ("listening", "an apology", "daily texts", "same city",
                           "protect solo time", "compromise",
                           "talk it through", "consistent actions", "lifestyle pace",
                           "shared views", "moderate", "yes"):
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

    def test_personalized_psychological_and_political_questions(self):
        b = self.new("two", "b", profession="Designer", location="Mumbai",
                     personalityType=["Calm"], hobbies=["Painting"])
        q1_a = self.a.turn("open conversation")
        q1_b = b.turn("open conversation")
        self.assertIn("Pune", q1_a)
        self.assertIn("Mumbai", q1_b)
        q_support = b.turn("same city")
        self.assertIn("Designer", q_support)
        self.assertIn("calm", q_support)
        q_repair = b.turn("space")
        self.assertIn("cool down", q_repair)
        b.turn("apology")
        b.turn("daily texts")
        q_bound = b.turn("protect solo time")
        self.assertIn("long-term", q_bound.lower())
        q_attach = b.turn("couple autonomy")
        self.assertIn("stress hits", q_attach)
        q_trust = b.turn("process alone")
        self.assertIn("build trust", q_trust)
        q_future = b.turn("consistent actions")
        self.assertIn("Designer", q_future)
        q_pol_fit = b.turn("lifestyle pace")
        self.assertIn("couple autonomy", q_pol_fit)
        q_pol = b.turn("welcome debate")
        self.assertIn("welcome political debate", q_pol)

    def test_relaxed_interview_matching(self):
        b = self.new("two", "b")
        self.assertIn("overwhelmed", b.turn("open conversation"))
        for reply in (
            "I think listening helps", "option 1", "texting works for me",
            "option 1", "negotiate a routine", "compromise",
            "talk it through", "consistent actions", "lifestyle pace", "skip",
        ):
            out = b.turn(reply)
            self.assertNotIn("Please choose an option", out)
        self.assertIn("Shall I save", out)
