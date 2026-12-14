from app.profile_schema import empty_profile
from app.validate_profile import validate_profile

def test_empty_profile_is_draft():
    draft = empty_profile()
    assert draft["status"] == "draft"
    assert draft["profile"]["hobbies"] is None

def test_allowed_hobbies():
    assert validate_profile({"hobbies": ["Traveling", "Music"]}) == []

def test_reject_unknown_hobby():
    errors = validate_profile({"hobbies": ["Teleportation"]})
    assert errors
