import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from app.conversation_manager import ConversationState
from app.localized_prompts import spoken_prompt
from app.onboarding import Onboarding
from app.profile_manager import ProfileManager
from app.progress import Progress
from agent import OnboardingAgent, StopResponse


class ResumeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "drafts.db"

    def agent(self):
        a = SimpleNamespace(progress=Progress("alice", self.path), flow=Onboarding(),
                            state=ConversationState(), profile_manager=ProfileManager(),
                            session=Mock(), turn_lock=asyncio.Lock(), change_language=AsyncMock())
        a.process_turn = OnboardingAgent.process_turn.__get__(a)
        return a

    async def turn(self, a, text):
        with self.assertRaises(StopResponse):
            await OnboardingAgent.on_user_turn_completed(a, Mock(), SimpleNamespace(text_content=text))

    async def test_reconnect(self):
        a = self.agent()
        for word in ("English", "skip", "25", "skip"):
            await self.turn(a, word)
        self.assertIsNone(Progress("bob", self.path).load())
        b = self.agent()
        import time
        now = time.time()
        with patch("app.progress.time.time", return_value=now + 7200):
            await OnboardingAgent.on_enter(b)
        self.assertEqual(b.flow.current.id, 4)
        self.assertEqual(b.flow.draft["evidence"]["age"], "25")
        self.assertIn(b.flow.prompt(), b.session.say.call_args.args[0])
        await self.turn(b, "skip")
        self.assertEqual(b.flow.current.id, 5)
        await self.turn(b, "stop")
        self.assertIsNone(b.progress.load())

    async def test_language_review_expiry(self):
        a = self.agent()
        a.progress.save(a.flow, "bn-IN", True)
        await OnboardingAgent.on_enter(a)
        self.assertEqual(a.change_language.await_args.args[0], "bn-IN")
        self.assertFalse(a.profile_manager.pending_confirmation)
        self.assertIn("Review my profile", a.session.say.call_args.args[0])
        with patch("app.progress.time.time", return_value=10**11):
            self.assertIsNone(a.progress.load())

    async def test_repeat_interrupted_question(self):
        for language, pause, resume in [("hi-IN", "अभी रुकिए", "आगे बढ़ें"),
                                        ("bn-IN", "একটু থামুন", "চালিয়ে যান"),
                                        ("en-IN", "pause", "resume")]:
            a = self.agent()
            a.state.set_language(language)
            a.flow.skip(range(1, 6))
            a.flow.status[6] = "needs-clarification"
            expected = spoken_prompt(a.flow, language)
            await self.turn(a, pause)
            await self.turn(a, resume)
            self.assertTrue(a.session.say.call_args.args[0].endswith(expected))
            await self.turn(a, pause)
            b = self.agent()
            await OnboardingAgent.on_enter(b)
            self.assertEqual(b.flow.current.id, 6)
            self.assertTrue(b.session.say.call_args.args[0].endswith(expected))
            b.session.generate_reply.assert_not_called()

    def test_all_translations(self):
        for language, script in [("hi-IN", "[अ-ह]"), ("bn-IN", "[অ-হ]")]:
            flow = Onboarding()
            for number in range(1, 24):
                prompt = spoken_prompt(flow, language)
                self.assertRegex(prompt, script)
                self.assertEqual(prompt.count("?"), 1)
                flow.status[number] = "needs-clarification"
                follow_up = spoken_prompt(flow, language)
                self.assertNotEqual(prompt, follow_up)
                self.assertRegex(follow_up, script)
                self.assertEqual(follow_up.count("?"), 1)
                flow.skip([number])

    async def test_finalized_clears_checkpoint(self):
        a = self.agent()
        await self.turn(a, "English")
        a.profile_manager.finalized = True
        await self.turn(a, "Confirm my profile")
        self.assertIsNone(a.progress.load())
