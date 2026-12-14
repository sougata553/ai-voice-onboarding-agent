
import json

from app.profile_extractor import ProfileExtractor
from app.validate_profile import validate_profile


history = [
    {
        "role": "assistant",
        "text": "May I know your name?",
    },
    {
        "role": "user",
        "text": "My name is Rahul.",
    },
    {
        "role": "assistant",
        "text": "Where do you live?",
    },
    {
        "role": "user",
        "text": "I live in Delhi.",
    },
    {
        "role": "user",
        "text": "Actually, I live in Mumbai.",
    },
    {
        "role": "assistant",
        "text": "What do you do?",
    },
    {
        "role": "user",
        "text": "I am a software engineer.",
    },
    {
        "role": "assistant",
        "text": "What are your hobbies?",
    },
    {
        "role": "user",
        "text": "I enjoy music and traveling.",
    },
    {
        "role": "assistant",
        "text": "What relationship are you looking for?",
    },
    {
        "role": "user",
        "text": "A long-term relationship.",
    },
    {
        "role": "assistant",
        "text": "Do you smoke?",
    },
    {
        "role": "user",
        "text": "No, I never smoke.",
    },
    {
        "role": "assistant",
        "text": "Do you drink?",
    },
    {
        "role": "user",
        "text": "I would like to skip that question.",
    },
]


def main():

    extractor = ProfileExtractor()

    print("Extracting profile...")

    draft = extractor.extract(history)

    errors = validate_profile(
        draft["profile"]
    )

    print("\nExtracted profile:\n")

    print(
        json.dumps(
            draft,
            indent=2,
            ensure_ascii=False,
        )
    )

    print("\nValidation errors:", errors)

    profile = draft["profile"]

    assert not errors
    assert profile["name"] == "Rahul"
    assert profile["location"] == "Mumbai"
    assert profile["profession"] == "software engineer" \
        or str(profile["profession"]).lower() == "software engineer"
    assert set(profile["hobbies"] or []) == {
        "Music", "Traveling"
    }
    assert profile["lookingFor"] == "Long-term Relationship"
    assert profile["smoking"] == "No"
    assert profile["drinking"] is None
    assert "drinking" in draft["skipped_fields"]
    assert profile["personalityType"] is None

    print("\nAll extraction checks passed.")


if __name__ == "__main__":
    main()
