
import unittest

from app.conversation_manager import (
    ConversationState,
)

from app.language_manager import (
    detect_language,
)

from app.prompts import (
    build_onboarding_prompt,
)


class TestConversationState(unittest.TestCase):

    def test_user_message(self):

        state = ConversationState()

        state.add_user_message(
            "My name is Rahul"
        )

        self.assertEqual(
            state.user_turns, 1
        )

        self.assertEqual(
            state.history[0]["role"],
            "user"
        )

    def test_assistant_message(self):

        state = ConversationState()

        state.add_assistant_message(
            "Nice to meet you"
        )

        self.assertEqual(
            state.assistant_turns, 1
        )

    def test_empty_message(self):

        state = ConversationState()

        state.add_user_message("   ")

        self.assertEqual(
            state.user_turns, 0
        )

    def test_session_isolation(self):

        first = ConversationState()
        second = ConversationState()

        first.add_user_message("Hello")

        self.assertEqual(
            len(second.history), 0
        )


class TestLanguageManager(unittest.TestCase):

    def test_english(self):

        self.assertEqual(
            detect_language("Hello"),
            "en-IN"
        )

    def test_hindi_request(self):

        self.assertEqual(
            detect_language(
                "Can we speak in Hindi?"
            ),
            "hi-IN"
        )

    def test_bengali_request(self):

        self.assertEqual(
            detect_language(
                "Speak in Bengali"
            ),
            "bn-IN"
        )

    def test_hindi_script(self):

        self.assertEqual(
            detect_language(
                "मेरा नाम राहुल है"
            ),
            "hi-IN"
        )

    def test_bengali_script(self):

        self.assertEqual(
            detect_language(
                "আমার নাম রাহুল"
            ),
            "bn-IN"
        )

    def test_language_persistence(self):

        self.assertEqual(
            detect_language(
                "Rahul",
                "hi-IN"
            ),
            "hi-IN"
        )

    def test_switch_back_to_english(self):

        self.assertEqual(
            detect_language(
                "Switch to English",
                "hi-IN"
            ),
            "en-IN"
        )


class TestPrompt(unittest.TestCase):

    def test_schema_options(self):

        prompt = build_onboarding_prompt()

        self.assertIn(
            "Long-term Relationship",
            prompt
        )

    def test_language(self):

        prompt = build_onboarding_prompt(
            "Hindi"
        )

        self.assertIn(
            "Your current response language is Hindi",
            prompt
        )


if __name__ == "__main__":
    unittest.main()
