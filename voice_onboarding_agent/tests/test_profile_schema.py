import unittest
from app.profile_schema import empty_profile
from app.validate_profile import validate_profile

class SchemaTests(unittest.TestCase):
    def test_empty_profile_is_draft(self):
        draft = empty_profile()
        assert draft["status"] == "draft"
        assert draft["profile"]["hobbies"] is None

    def test_allowed_hobbies(self):
        assert validate_profile({"hobbies": ["Traveling", "Music"]}) == []

    def test_allow_free_text_hobby(self):
        errors = validate_profile({"hobbies": ["Teleportation"]})
        assert not errors
