import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock

from app.conversation_manager import ConversationState
from app.language_manager import detect_language
from app.onboarding import Onboarding
from app.profile_extractor import ProfileExtractor, build_extraction_prompt
from app.profile_manager import ProfileManager
from app.profile_schema import PROFILE_FIELDS, empty_profile
from app.question_bank import QUESTIONS
from app.validate_profile import validate_profile


def answer(**values):
    evidence = {k: str(v) for k, v in values.items()}
    return ProfileExtractor.clean_result(
        {"profile": values, "evidence": evidence}, list(evidence.values())
    )


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.flow = Onboarding()
        self.flow.apply(answer(age=25))

    def test_every_topic(self):
        flow = self.flow
        fields = {f for q in QUESTIONS for f in q.fields}
        self.assertEqual(fields, set(PROFILE_FIELDS) - {"address"})
        self.assertEqual(len(QUESTIONS), 23)
        values = dict(heightCm=175, preferredAgeMin=22, preferredAgeMax=30)
        for q in QUESTIONS:
            if q.id == 2:
                continue
            self.assertEqual(flow.current, q)
            for field in q.fields:
                spec = PROFILE_FIELDS[field]
                values.setdefault(field, ["Painting"] if spec["type"] == "array"
                                  else spec.get("allowed_values", ["Example"])[0])
            flow.apply(answer(**{f: values[f] for f in q.fields}))
        self.assertIsNone(flow.current)
        self.assertEqual(set(flow.status.values()), {"answered"})
        self.assertEqual(set(flow.draft["evidence"]), fields)
        self.assertIn(json.dumps(empty_profile()), build_extraction_prompt())

    def test_multiple_switch_skip_correct(self):
        flow = self.flow
        flow.apply(answer(name="Mira", location="Pune", profession="Teacher"))
        for text, code in [("हिंदी में", "hi-IN"), ("বাংলায় বলুন", "bn-IN")]:
            self.assertEqual(detect_language(text), code)
            self.assertTrue(flow.handle_control(text))
            self.assertEqual(flow.current.id, 3)
        flow.handle_control("বাদ দিন")
        flow.handle_control("skip")
        self.assertEqual(flow.current.id, 6)
        flow.apply(answer(location="Delhi"))
        self.assertEqual(flow.draft["evidence"]["location"], "Delhi")
        self.assertEqual(flow.status[6], "needs-clarification")

    def test_name_first_and_individual_skips(self):
        flow = Onboarding()
        self.assertEqual(flow.prompt(), QUESTIONS[0].text)
        flow.apply(answer(name="Mira"))
        self.assertEqual(flow.prompt(), QUESTIONS[1].text)
        flow.handle_control("১৮")
        self.assertEqual(flow.prompt(), QUESTIONS[2].text)
        flow.handle_control("skip")
        self.assertEqual(flow.current.id, 4)
        flow.skip(range(4, 20))
        self.assertEqual(flow.current.id, 20)
        flow.handle_control("I prefer not to say")
        self.assertEqual(flow.current.id, 21)
        for field in ("gender", "religiousBeliefs"):
            self.assertIsNone(flow.draft["profile"][field])
            self.assertIn(field, flow.draft["skipped_fields"])

    def test_optional_age(self):
        flow = Onboarding()
        flow.handle_control("skip")
        flow.handle_control("121")
        self.assertEqual(flow.status[2], "needs-clarification")
        flow.handle_control("skip")
        self.assertEqual(flow.current.id, 3)
        manager = ProfileManager()
        manager.set_draft(flow.draft)
        with tempfile.TemporaryDirectory() as directory:
            data = json.loads(manager.confirm_and_export(directory).read_text(encoding="utf8"))
            self.assertIsNone(data["profile"]["age"])
            self.assertIn("age", data["skipped_fields"])

    def test_language_choice_preserves_name(self):
        for text, code in [("Hindi.", "hi-IN"), ("বাংলা", "bn-IN"), ("English", "en-IN")]:
            flow = Onboarding()
            self.assertEqual(detect_language(text), code)
            self.assertTrue(flow.handle_control(text))
            self.assertEqual(flow.current.id, 1)

    def test_normalized_height(self):
        for text in ("5 feet 10 inches", "1.78 m", "178 cm"):
            flow = Onboarding()
            flow.handle_control("skip")
            flow.handle_control("28")
            flow.skip([1, 3, 4, 5])
            self.assertTrue(flow.handle_control(text))
            self.assertEqual(flow.draft["profile"]["heightCm"], 178)
            self.assertEqual(flow.draft["evidence"]["heightCm"], text)

    def test_ranges(self):
        for data in [dict(age=True), dict(heightCm=10), dict(heightCm=300),
                     dict(preferredAgeMin=17), dict(preferredAgeMax=150),
                     dict(preferredAgeMin=28, preferredAgeMax=22)]:
            self.assertTrue(validate_profile(data))
        self.flow.apply(answer(preferredAgeMin=30, preferredAgeMax=20))
        self.assertEqual(self.flow.status[12], "needs-clarification")
        self.flow.apply(answer(preferredAgeMin=21, preferredAgeMax=29))
        self.assertEqual(self.flow.status[12], "answered")

    def test_closed_option_normalization_and_validation(self):
        self.assertTrue(validate_profile({"gender": "Main"}))
        self.assertTrue(validate_profile({"interestedIn": "Ben"}))
        for raw, expected in [("ban", "Man"), ("main", "Man"), ("male", "Man"), ("I am a woman", "Woman")]:
            flow = Onboarding()
            flow.skip([1, 2])
            self.assertTrue(flow.handle_control(raw))
            self.assertEqual(flow.draft["profile"]["gender"], expected)
        for raw, expected in [("ben", "Men"), ("I am interested in women", "Women"), ("all genders", "Everyone")]:
            flow = Onboarding()
            flow.skip([1, 2, 3])
            self.assertTrue(flow.handle_control(raw))
            self.assertEqual(flow.draft["profile"]["interestedIn"], expected)
        flow = Onboarding()
        flow.skip(range(1, 11))
        self.assertTrue(flow.handle_control("serious relationship"))
        self.assertEqual(flow.draft["profile"]["lookingFor"], "Long-term Relationship")


class VoiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_early_review_correction_and_confirmation(self):
        from agent import OnboardingAgent, StopResponse

        manager = ProfileManager()
        agent = SimpleNamespace(flow=Onboarding(), profile_manager=manager,
                                session=Mock(), state=ConversationState(), extractor=Mock(),
                                change_language=AsyncMock())
        agent.review_profile = OnboardingAgent.review_profile.__get__(agent)
        agent.confirm_profile = OnboardingAgent.confirm_profile.__get__(agent)
        handle = agent.session.say.return_value
        handle.done.return_value = True
        handle.interrupted = False
        handle.exception.return_value = None

        async def turn(text):
            with self.assertRaises(StopResponse):
                await OnboardingAgent.process_turn(agent, Mock(), SimpleNamespace(text_content=text))

        with tempfile.TemporaryDirectory() as directory:
            export = manager.confirm_and_export
            manager.confirm_and_export = lambda: export(directory)
            await OnboardingAgent.on_enter(agent)
            self.assertEqual(
                agent.session.say.call_args.args[0],
                "Hello, I am Simran, your onboarding agent. You can skip any questions. May I know your name?",
            )
            await turn("skip")
            self.assertEqual(agent.flow.current.id, 2)
            for text in ("17", "finish", "Confirm my profile", "Review my profile"):
                await turn(text)
            agent.extractor.extract.assert_not_called()
            agent.extractor.extract.return_value = answer(location="Delhi")
            await turn("Actually I live in Delhi")
            await turn("Confirm my profile")
            self.assertFalse(manager.finalized)
            await turn("Review my profile")
            handle.interrupted = True
            await turn("Confirm my profile")
            self.assertFalse(manager.finalized)
            handle.interrupted = False
            await turn("Review my profile")
            await turn("Confirm my profile")
            result = json.loads(manager.output_path.read_text(encoding="utf8"))
            self.assertEqual(result["profile"]["location"], "Delhi")
            self.assertIsNone(result["profile"]["gender"])
            self.assertEqual(result["profile"]["age"], 17)
            self.assertEqual(result["age_source"], "self-reported")

    async def test_mid_onboarding_field_correction_acknowledgement(self):
        from agent import OnboardingAgent, StopResponse

        manager = ProfileManager()
        agent = SimpleNamespace(flow=Onboarding(), profile_manager=manager,
                                session=Mock(), state=ConversationState(), extractor=Mock(),
                                change_language=AsyncMock())
        handle = agent.session.say.return_value
        handle.done.return_value = True
        handle.interrupted = False
        handle.exception.return_value = None

        async def turn(text):
            with self.assertRaises(StopResponse):
                await OnboardingAgent.process_turn(agent, Mock(), SimpleNamespace(text_content=text))

        await OnboardingAgent.on_enter(agent)
        agent.extractor.extract.return_value = answer(name="Sougata", surname="Ghosh")
        await turn("My name is Sougata Ghosh")
        self.assertEqual(agent.flow.current.id, 2)
        await turn("28")
        self.assertEqual(agent.flow.current.id, 3)
        agent.extractor.extract.return_value = answer(name="Bla Bla")
        await turn("My name is Bla Bla not Sougata Ghosh")
        self.assertEqual(agent.flow.draft["profile"]["name"], "Bla Bla")
        self.assertIn("Okay, updated your first name to Bla Bla.", agent.session.say.call_args.args[0])
