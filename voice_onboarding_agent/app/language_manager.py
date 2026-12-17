
import re


SUPPORTED_LANGUAGES = {
    "en-IN": "English",
    "hi-IN": "Hindi",
    "bn-IN": "Bengali",
}


LANGUAGE_CHOICES = {
    "english": "en-IN", "अंग्रेजी": "en-IN", "ইংরেজি": "en-IN",
    "hindi": "hi-IN", "हिंदी": "hi-IN", "हिन्दी": "hi-IN", "হিন্দি": "hi-IN",
    "bengali": "bn-IN", "bangla": "bn-IN", "বাংলা": "bn-IN", "बंगाली": "bn-IN",
}


LANGUAGE_PATTERNS = {

    "en-IN": [
        "speak in english",
        "switch to english",
        "continue in english",
        "english please",
        "english mein",
        "english me",
        "अंग्रेजी में",
        "अंग्रेज़ी में",
        "ইংরেজিতে বলুন",
    ],

    "hi-IN": [
        "speak in hindi",
        "switch to hindi",
        "continue in hindi",
        "hindi please",
        "hindi mein",
        "hindi me",
        "हिंदी में",
        "हिन्दी में",
        "हिंदी बोलिए",
        "হিন্দিতে বলুন",
    ],

    "bn-IN": [
        "speak in bengali",
        "switch to bengali",
        "continue in bengali",
        "bengali please",
        "bangla please",
        "bangla bolo",
        "বাংলায় বলুন",
        "বাংলায় বলুন",
        "বাংলায় কথা",
        "বাংলা বলুন",
    ],
}


def detect_language(
    text: str,
    current_language: str = "en-IN",
) -> str:

    normalized = text.lower().strip(" .!?।,")
    if normalized in LANGUAGE_CHOICES:
        return LANGUAGE_CHOICES[normalized]

    # Explicit language switching requests
    for code, patterns in LANGUAGE_PATTERNS.items():

        if any(
            pattern in normalized
            for pattern in patterns
        ):
            return code

    # Detect Bengali script
    bengali_chars = re.findall(
        r"[\u0980-\u09FF]",
        text
    )

    # Detect Devanagari script
    hindi_chars = re.findall(
        r"[\u0900-\u097F]",
        text
    )

    if len(bengali_chars) >= 3:
        if len(bengali_chars) > len(hindi_chars):
            return "bn-IN"

    if len(hindi_chars) >= 3:
        return "hi-IN"

    # Keep the current language for short English
    # words, names, or mixed-language answers.
    return current_language


def get_language_name(code: str) -> str:

    return SUPPORTED_LANGUAGES.get(
        code,
        "English"
    )
