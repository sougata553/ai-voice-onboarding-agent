"""
Prototype profile shape based on the supplied onboarding plan/schema summary.

Important:
- This is a draft output contract, not a MongoDB model.
- Only populate fields explicitly stated by the user.
- `None` means not collected / skipped / not stated.
- Keep the original answer in `evidence` for later review.
"""

PROFILE_FIELDS = {
    "name": {"type": "string", "description": "User's stated name"},
    "surname": {"type": "string", "description": "User's stated surname"},
    "location": {"type": "string", "description": "City or area stated by user"},
    "address": {"type": "string", "description": "Optional address, only if volunteered"},
    "profession": {"type": "string", "description": "Profession stated by user"},
    "education": {
        "type": "string",
        "allowed_values": [
            "Bachelors", "In College", "High School", "PhD",
            "In Grad School", "Masters", "Tech School"
        ],
    },
    "university": {"type": "string"},
    "hobbies": {
        "type": "array",
        "allowed_values": [
            "Photography", "Traveling", "Art", "Dancing", "Politics",
            "Outdoor Activities", "Learning", "Music", "Others"
        ],
    },
    "lookingFor": {
        "type": "string",
        "allowed_values": [
            "Long-term Relationship", "Short-term Relationship", "Fun partner",
            "Netflix and Chill", "New Friends", "Still figuring out"
        ],
    },
    "drinking": {"type": "string", "allowed_values": ["Yes", "No", "Occasionally"]},
    "smoking": {"type": "string", "allowed_values": ["Yes", "No", "Occasionally"]},
    "workout": {
        "type": "string",
        "allowed_values": ["Everyday", "Often", "Sometimes", "Never"],
    },
    "personalityType": {
        "type": "array",
        "allowed_values": [
            "Adventurous", "Ambitious", "Creative", "Easy going", "Extroverted",
            "Introverted", "Intellectual", "Romantic", "Spontaneous", "Humorous",
            "Empathetic", "Adventurer", "Optimistic", "Pragmatic", "Mindful", "Curious"
        ],
    },
    "introduction": {"type": "string"},
}

def empty_profile() -> dict:
    return {
        "status": "draft",
        "profile": {field: None for field in PROFILE_FIELDS},
        "evidence": {},
        "skipped_fields": [],
        "needs_review": [],
    }
