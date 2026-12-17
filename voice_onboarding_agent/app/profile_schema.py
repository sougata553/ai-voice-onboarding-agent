"""
Prototype profile shape based on the supplied onboarding plan/schema summary.

Important:
- This is a draft output contract, not a MongoDB model.
- Only populate fields explicitly stated by the user.
- `None` means not collected / skipped / not stated.
- Keep the original answer in `evidence` for later review.
"""

PROFILE_FIELDS = {
    "age": {"type": "integer", "min": 1, "max": 120},
    "heightCm": {"type": "integer", "min": 50, "max": 275},
    "preferredAgeMin": {"type": "integer", "min": 18, "max": 120},
    "preferredAgeMax": {"type": "integer", "min": 18, "max": 120},
    "gender": {
        "type": "string",
        "allowed_values": ["Man", "Woman", "Non-binary"],
    },
    "interestedIn": {
        "type": "string",
        "allowed_values": ["Men", "Women", "Non-binary", "Everyone"],
    },
    "relationshipHistory": {"type": "string"},
    "partnerQualities": {"type": "string"},
    "relationshipValues": {"type": "string"},
    "partnerLifestylePreferences": {"type": "string"},
    "religiousBeliefs": {"type": "string"},
    "interfaithPreference": {
        "type": "string",
        "allowed_values": ["Yes", "No", "Open"],
    },
    "dealBreakers": {"type": "string"},
    "name": {"type": "string", "description": "User's stated name"},
    "surname": {"type": "string", "description": "User's stated surname"},
    "location": {"type": "string", "description": "City or area stated by user"},
    "address": {"type": "string", "description": "Disabled, always null"},
    "profession": {"type": "string", "description": "Profession stated by user"},
    "education": {
        "type": "string",
        "allowed_values": [
            "Bachelors", "In College", "High School", "PhD",
            "In Grad School", "Masters", "Tech School"
        ],
    },
    "university": {"type": "string"},
    "hobbies": {"type": "array"},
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
    "personalityType": {"type": "array"},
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


FIELD_ALIASES = {
    "gender": {
        "man": "Man", "male": "Man", "men": "Man", "main": "Man", "ban": "Man",
        "mail": "Man", "m": "Man", "boy": "Man", "guy": "Man", "gentleman": "Man",
        "पुरुष": "Man", "लड़का": "Man", "পুরুষ": "Man", "ছেলে": "Man",
        "woman": "Woman", "female": "Woman", "women": "Woman", "human": "Woman",
        "girl": "Woman", "lady": "Woman", "f": "Woman",
        "महिला": "Woman", "लड़की": "Woman", "औरत": "Woman", "মহিলা": "Woman", "মেয়ে": "Woman",
        "non-binary": "Non-binary", "non binary": "Non-binary", "nonbinary": "Non-binary", "nb": "Non-binary",
    },
    "interestedIn": {
        "men": "Men", "man": "Men", "male": "Men", "ben": "Men", "ban": "Men",
        "main": "Men", "mail": "Men", "boys": "Men", "guys": "Men",
        "पुरुष": "Men", "ছেলে": "Men",
        "women": "Women", "woman": "Women", "female": "Women", "girls": "Women",
        "ladies": "Women", "महिला": "Women", "মেয়ে": "Women",
        "non-binary": "Non-binary", "non binary": "Non-binary", "nonbinary": "Non-binary", "nb": "Non-binary",
        "everyone": "Everyone", "all": "Everyone", "all genders": "Everyone",
        "anyone": "Everyone", "both": "Everyone", "men and women": "Everyone", "women and men": "Everyone",
    },
    "education": {
        "bachelors": "Bachelors", "bachelor": "Bachelors", "bachelor's": "Bachelors", "undergrad": "Bachelors",
        "in college": "In College", "college": "In College",
        "high school": "High School", "school": "High School",
        "phd": "PhD", "doctorate": "PhD",
        "in grad school": "In Grad School", "grad school": "In Grad School",
        "masters": "Masters", "master": "Masters", "master's": "Masters", "postgrad": "Masters",
        "tech school": "Tech School", "diploma": "Tech School",
    },
    "lookingFor": {
        "long-term relationship": "Long-term Relationship", "long term relationship": "Long-term Relationship",
        "long-term": "Long-term Relationship", "long term": "Long-term Relationship",
        "serious": "Long-term Relationship", "serious relationship": "Long-term Relationship",
        "marriage": "Long-term Relationship",
        "short-term relationship": "Short-term Relationship", "short term relationship": "Short-term Relationship",
        "short-term": "Short-term Relationship", "short term": "Short-term Relationship",
        "casual": "Short-term Relationship",
        "fun partner": "Fun partner", "fun": "Fun partner",
        "netflix and chill": "Netflix and Chill", "netflix": "Netflix and Chill",
        "new friends": "New Friends", "friends": "New Friends", "friendship": "New Friends",
        "still figuring out": "Still figuring out", "figuring out": "Still figuring out",
    },
    "drinking": {
        "yes": "Yes", "yeah": "Yes", "yep": "Yes", "haan": "Yes", "হ্যাঁ": "Yes",
        "no": "No", "nope": "No", "never": "No", "nahi": "No", "नहीं": "No", "না": "No",
        "occasionally": "Occasionally", "sometimes": "Occasionally", "socially": "Occasionally",
    },
    "smoking": {
        "yes": "Yes", "yeah": "Yes", "yep": "Yes", "haan": "Yes", "হ্যাঁ": "Yes",
        "no": "No", "nope": "No", "never": "No", "nahi": "No", "नहीं": "No", "না": "No",
        "occasionally": "Occasionally", "sometimes": "Occasionally", "socially": "Occasionally",
    },
    "workout": {
        "everyday": "Everyday", "every day": "Everyday", "daily": "Everyday",
        "often": "Often", "regularly": "Often", "frequently": "Often",
        "sometimes": "Sometimes", "occasionally": "Sometimes",
        "never": "Never", "no": "Never", "rarely": "Never",
    },
    "interfaithPreference": {
        "yes": "Yes", "yeah": "Yes", "sure": "Yes", "definitely": "Yes", "haan": "Yes", "হ্যাঁ": "Yes",
        "no": "No", "nope": "No", "not really": "No", "nahi": "No", "नहीं": "No", "না": "No",
        "open": "Open", "i am open": "Open", "depends": "Open",
    },
}


def normalize_field_value(field: str, value):
    if not isinstance(value, str):
        return value
    cleaned = " ".join(value.lower().strip(" .!?।,").split())
    aliases = FIELD_ALIASES.get(field)
    if aliases and cleaned in aliases:
        return aliases[cleaned]
    allowed = PROFILE_FIELDS.get(field, {}).get("allowed_values")
    if allowed:
        for option in allowed:
            if option.lower() == cleaned:
                return option
    return value
