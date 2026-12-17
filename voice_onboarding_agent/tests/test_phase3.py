
import json
import tempfile
import unittest

from app.profile_schema import empty_profile
from app.validate_profile import validate_profile
from app.profile_manager import ProfileManager
from app.profile_extractor import ProfileExtractor


class TestProfileValidation(unittest.TestCase):

    def test_valid_profile(self):

        self.assertEqual(
            validate_profile({
                "name": "Rahul",
                "smoking": "No",
            }),
            [],
        )

    def test_invalid_string(self):

        self.assertTrue(
            validate_profile({
                "name": 123,
            })
        )

    def test_invalid_enum(self):

        self.assertTrue(
            validate_profile({
                "smoking": "Maybe",
            })
        )

    def test_invalid_hobbies(self):

        self.assertTrue(
            validate_profile({
                "hobbies": "Music",
            })
        )

    def test_unknown_field(self):

        self.assertTrue(
            validate_profile({
                "unknown": None,
            })
        )

    def test_missing_values(self):

        self.assertEqual(
            validate_profile({
                "name": None,
            }),
            [],
        )


class TestProfileManager(unittest.TestCase):

    def setUp(self):

        self.manager = ProfileManager()

        self.draft = empty_profile()
        self.draft["profile"]["age"] = 25
        self.draft["evidence"]["age"] = "25"

        self.draft["profile"]["name"] = (
            "Rahul"
        )

        self.draft["evidence"]["name"] = (
            "My name is Rahul."
        )

    def test_set_draft(self):

        self.manager.set_draft(self.draft)

        self.assertTrue(
            self.manager.pending_confirmation
        )

    def test_summary(self):

        self.manager.set_draft(self.draft)

        summary = self.manager.build_summary()

        self.assertIn("Rahul", summary)

    def test_confirmation_required(self):

        with tempfile.TemporaryDirectory() as folder:

            with self.assertRaises(ValueError):

                self.manager.confirm_and_export(
                    folder
                )

    def test_invalidate_review(self):

        self.manager.set_draft(self.draft)

        self.manager.invalidate_review()

        self.assertFalse(
            self.manager.pending_confirmation
        )

    def test_export_after_confirmation(self):

        self.manager.set_draft(self.draft)

        with tempfile.TemporaryDirectory() as folder:

            path = self.manager.confirm_and_export(
                folder
            )

            self.assertTrue(path.exists())

            data = json.loads(
                path.read_text(
                    encoding="utf-8"
                )
            )

            self.assertEqual(
                data["status"],
                "finalized",
            )

            self.assertEqual(
                data["profile"]["name"],
                "Rahul",
            )

    def test_no_duplicate_export(self):

        self.manager.set_draft(self.draft)

        with tempfile.TemporaryDirectory() as folder:

            self.manager.confirm_and_export(
                folder
            )

            with self.assertRaises(ValueError):

                self.manager.confirm_and_export(
                    folder
                )

    def test_correction_invalidates_export(self):

        self.manager.set_draft(self.draft)

        self.manager.invalidate_review()

        with tempfile.TemporaryDirectory() as folder:

            with self.assertRaises(ValueError):

                self.manager.confirm_and_export(
                    folder
                )

    def test_session_isolation(self):

        other = ProfileManager()

        self.manager.set_draft(self.draft)

        self.assertNotEqual(
            self.manager.session_id,
            other.session_id,
        )

        self.assertIsNone(
            other.draft["profile"]["name"]
        )


class TestEvidence(unittest.TestCase):

    def test_fabricated_evidence(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "name": "Rahul"
                },
                "evidence": {
                    "name": "My name is Rahul."
                },
            },
            ["Hello there."],
        )

        self.assertIsNone(
            result["profile"]["name"]
        )

        self.assertIn(
            "name",
            result["needs_review"],
        )

    def test_valid_evidence(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "name": "Rahul"
                },
                "evidence": {
                    "name": "My name is Rahul."
                },
            },
            ["My name is Rahul."],
        )

        self.assertEqual(
            result["profile"]["name"],
            "Rahul",
        )

    def test_skipped_field(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "drinking": "Yes"
                },
                "evidence": {
                    "drinking": "Yes"
                },
                "skipped_fields": [
                    "drinking"
                ],
            },
            ["Yes", "Skip drinking question"],
        )

        self.assertIsNone(
            result["profile"]["drinking"]
        )


if __name__ == "__main__":
    unittest.main()
