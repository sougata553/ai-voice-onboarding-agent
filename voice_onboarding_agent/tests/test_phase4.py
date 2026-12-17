
import json
import tempfile
import unittest
import urllib.error

from unittest.mock import patch, Mock

from app.profile_schema import empty_profile
from app.profile_manager import ProfileManager
from app.profile_extractor import ProfileExtractor
from app.api_retry import request_with_retry


class TestExtractionSafety(unittest.TestCase):

    def test_unknown_field_ignored(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "unknown_field": "test"
                }
            },
            ["test"],
        )

        self.assertNotIn(
            "unknown_field",
            result["profile"],
        )

    def test_no_inferred_personality(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "personalityType": [
                        "Introverted"
                    ]
                },
                "evidence": {},
            },
            ["I enjoy reading books."],
        )

        self.assertIsNone(
            result["profile"]["personalityType"]
        )

    def test_address_excluded(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "address": "123 Example Street"
                },
                "evidence": {
                    "address": "123 Example Street"
                },
            },
            ["123 Example Street"],
        )

        self.assertIsNone(
            result["profile"]["address"]
        )

    def test_invalid_relationship(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "lookingFor": "Invalid"
                },
                "evidence": {
                    "lookingFor": "Invalid"
                },
            },
            ["Invalid"],
        )

        self.assertIsNone(
            result["profile"]["lookingFor"]
        )

        self.assertIn(
            "lookingFor",
            result["needs_review"],
        )

    def test_unresolved_contradiction(self):

        result = ProfileExtractor.clean_result(
            {
                "profile": {
                    "smoking": "Yes"
                },
                "evidence": {
                    "smoking": "I smoke"
                },
                "needs_review": [
                    "smoking"
                ],
            },
            [
                "I never smoke",
                "I smoke",
            ],
        )

        self.assertIsNone(
            result["profile"]["smoking"]
        )


class TestExportSafety(unittest.TestCase):

    def test_no_export_without_review(self):

        manager = ProfileManager()

        with tempfile.TemporaryDirectory() as folder:

            with self.assertRaises(ValueError):

                manager.confirm_and_export(
                    folder
                )

    def test_stale_review_rejected(self):

        manager = ProfileManager()

        draft = empty_profile()
        draft["profile"]["age"] = 25
        draft["evidence"]["age"] = "25"

        draft["profile"]["location"] = "Delhi"

        manager.set_draft(draft)

        manager.invalidate_review()

        with tempfile.TemporaryDirectory() as folder:

            with self.assertRaises(ValueError):

                manager.confirm_and_export(
                    folder
                )

    def test_review_snapshot_isolated(self):

        manager = ProfileManager()

        draft = empty_profile()
        draft["profile"]["age"] = 25
        draft["evidence"]["age"] = "25"

        draft["profile"]["location"] = "Mumbai"

        manager.set_draft(draft)

        draft["profile"]["location"] = "Delhi"

        with tempfile.TemporaryDirectory() as folder:

            path = manager.confirm_and_export(
                folder
            )

            data = json.loads(
                path.read_text(
                    encoding="utf-8"
                )
            )

            self.assertEqual(
                data["profile"]["location"],
                "Mumbai",
            )


class TestAPIRetry(unittest.TestCase):

    @patch("app.api_retry.time.sleep")
    @patch("app.api_retry.urllib.request.urlopen")
    def test_network_recovery(
        self,
        mock_open,
        mock_sleep,
    ):

        response = Mock()

        response.__enter__ = Mock(
            return_value=response
        )

        response.__exit__ = Mock(
            return_value=False
        )

        response.read.return_value = b"success"

        mock_open.side_effect = [
            urllib.error.URLError("Test timeout"),
            response,
        ]

        result = request_with_retry(
            Mock()
        )

        self.assertEqual(
            result,
            b"success",
        )

        self.assertEqual(
            mock_open.call_count,
            2,
        )

    @patch("app.api_retry.urllib.request.urlopen")
    def test_authentication_not_retried(
        self,
        mock_open,
    ):

        mock_open.side_effect = (
            urllib.error.HTTPError(
                url="https://example.com",
                code=401,
                msg="Unauthorized",
                hdrs={},
                fp=None,
            )
        )

        with self.assertRaises(
            urllib.error.HTTPError
        ):

            request_with_retry(Mock())

        self.assertEqual(
            mock_open.call_count,
            1,
        )

    @patch("app.api_retry.time.sleep")
    @patch("app.api_retry.urllib.request.urlopen")
    def test_retry_limit(
        self,
        mock_open,
        mock_sleep,
    ):

        mock_open.side_effect = (
            urllib.error.URLError(
                "Network unavailable"
            )
        )

        with self.assertRaises(
            urllib.error.URLError
        ):

            request_with_retry(
                Mock(),
                max_attempts=3,
            )

        self.assertEqual(
            mock_open.call_count,
            3,
        )


if __name__ == "__main__":
    unittest.main()
