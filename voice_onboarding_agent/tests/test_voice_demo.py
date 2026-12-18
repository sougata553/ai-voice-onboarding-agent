import asyncio
import os
import tempfile
import unittest
from contextlib import closing
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock, patch

from agent import VoiceDemoAgent, StopResponse
from agent2_voice import respond
from app.conversation_manager import ConversationState
from app.database.connection import Store
from app.onboarding import Onboarding
from app.profile_manager import ProfileManager
from app.profile_extractor import ProfileExtractor


class Caller(VoiceDemoAgent):
    def __init__(self, folder):
        self.flow = Onboarding()
        self.state = ConversationState()
        self.extractor = Mock()
        self.profile_manager = ProfileManager()
        self.profile_manager.confirm_and_export = partial(self.profile_manager.confirm_and_export, folder)
        self.review_handle = None
        self.change_language = AsyncMock()
        self.audio = Mock()
        handle = self.audio.say.return_value
        handle.done.return_value = True
        handle.exception.return_value = None
        handle.interrupted = False

    @property
    def session(self):
        return self.audio


class DemoTests(unittest.IsolatedAsyncioTestCase):
    async def turn(self, caller, text):
        with self.assertRaises(StopResponse):
            await caller.process_turn(Mock(), SimpleNamespace(text_content=text))

    async def test_two_callers(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, AGENT2_DATABASE_URL=str(Path(folder)/"demo.db"), AGENT2_PROVIDER="mock"
        ), patch("agent2_voice.EnrichmentVoice", side_effect=lambda uid: uid):
            ids = []
            for gender, interest in [("Man", "Women"), ("Woman", "Men")]:
                caller = Caller(folder)
                caller.subject = "console:" + gender
                await caller.on_enter()
                self.assertEqual(caller.stage, "onboarding")
                self.assertEqual(
                    caller.audio.say.call_args.args[0],
                    "Hello, I am Simran, your onboarding agent. You can skip any questions. May I know your name?",
                )
                await self.turn(caller, "skip")
                await self.turn(caller, "28")
                fields = dict(gender=gender, interestedIn=interest, lookingFor="Long-term Relationship",
                              relationshipValues="Trust", partnerQualities="Kind", location="Pune")
                caller.flow.apply(ProfileExtractor.clean_result(
                    dict(profile=fields, evidence=fields), list(fields.values())))
                await self.turn(caller, "Review my profile")
                await self.turn(caller, "Confirm my profile")
                self.assertEqual(caller.stage, "closed")
                caller.audio.update_agent.assert_not_called()
                uid = caller.subject
                ids.append(uid)
                if len(ids) == 1:
                    self.assertIn("No preliminary", respond(uid, "open conversation"))
                self.assertEqual(uid, "console:" + gender)
            for uid in ids:
                returning = Caller(folder)
                returning.subject = uid
                await returning.on_enter()
                returning.audio.update_agent.assert_called_once_with(uid)
                self.assertIn("overwhelmed", respond(uid, "open conversation"))
                for answer in ["listening", "an apology", "daily texts", "same city",
                           "protect solo time", "compromise",
                           "talk it through", "consistent actions", "lifestyle pace",
                           "shared views", "moderate", "yes"]:
                    respond(uid, answer)
            self.assertNotEqual(*ids)
            for uid in ids:
                reply = respond(uid, "Show me my matches")
                self.assertIn("Alignment", reply)
                self.assertIn("Match room", reply)
            from app.agent2.service import Agent2
            with closing(Store(str(Path(folder)/"demo.db"))) as db:
                u1, u2 = Agent2(db, ids[0]), Agent2(db, ids[1])
                room_id = u1.rooms()[0]["roomId"]
                self.assertEqual(room_id, u2.rooms()[0]["roomId"])
                u1.send_chat(room_id, "Hey! Nice to match with you.")
                u2.send_chat(room_id, "Hi! Coffee sounds great.")
                history = u1.chat_history(room_id)
                self.assertEqual([m["body"] for m in history], [
                    "Hey! Nice to match with you.",
                    "Hi! Coffee sounds great.",
                ])

    async def test_stops(self):
        caller = Caller(".")
        await caller.on_enter()
        await self.turn(caller, "stop")
        self.assertEqual(caller.stage, "closed")
        caller.audio.update_agent.assert_not_called()

        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, AGENT2_DATABASE_URL=str(Path(folder)/"stops.db"), AGENT2_PROVIDER="mock"
        ):
            for idx, age_word in enumerate(("17", "skip")):
                caller = Caller(folder)
                caller.subject = f"console:ineligible-{idx}"
                await caller.on_enter()
                await self.turn(caller, "skip")
                await self.turn(caller, age_word)
                await self.turn(caller, "finish")
                await self.turn(caller, "Review my profile")
                await self.turn(caller, "Confirm my profile")
                self.assertEqual(caller.stage, "closed")
                caller.audio.update_agent.assert_not_called()
                with closing(Store(str(Path(folder)/"stops.db"))) as db:
                    self.assertEqual(db.one("SELECT eligible FROM profiles WHERE uid=?", caller.subject), (0,))

            caller = Caller(folder)
            caller.subject = "console:adult"
            await caller.on_enter()
            await self.turn(caller, "skip")
            await self.turn(caller, "25")
            await self.turn(caller, "finish")
            await self.turn(caller, "Review my profile")
            await self.turn(caller, "Confirm my profile")
            self.assertEqual(caller.stage, "closed")
            caller.audio.update_agent.assert_not_called()
            with closing(Store(str(Path(folder)/"stops.db"))) as db:
                row = db.one("SELECT eligible FROM profiles WHERE uid=?", caller.subject)
                self.assertEqual(row, (1,))
