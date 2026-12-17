from app.agent2.questions import TOPICS
from app.database.connection import now
from app.profile_schema import PROFILE_FIELDS

HARD = {"smoking", "drinking", "workout", "distance"}
DIMENSIONS = ("values", "qualities", "goals", "communication", "lifestyle", "interests", "practical")


def proposal(key, value, kind="SOFT_PREFERENCE", importance="Medium"):
    if key not in TOPICS or importance not in ("Low", "Medium", "High"):
        raise ValueError("Invalid topic or importance")
    if kind not in ("HARD_FILTER", "SOFT_PREFERENCE", "NO_PREFERENCE"):
        raise ValueError("Invalid preference type")
    if not isinstance(value, str) or not 0 < len(value.strip()) <= 500:
        raise ValueError("Please give a concise answer")
    evidence = value.strip()
    value = evidence.casefold()
    if any(marker in value for marker in ("api_key", "password=", "bearer ", "sk-proj-")):
        raise ValueError("Do not provide credentials")
    if value in ("no preference", "remove", "none"):
        kind = "NO_PREFERENCE"
    if kind == "HARD_FILTER" and key == "distance" and value != "local":
        raise ValueError("Use require distance local or remove distance")
    if kind == "HARD_FILTER" and key not in HARD:
        raise ValueError("Unsupported strict rule. Choose smoking, drinking, workout or distance")
    if kind == "NO_PREFERENCE":
        value = None
    elif key == "dealBreakers" and value != "all covered by confirmed rules":
        raise ValueError("Use require followed by a supported field and value, or skip")
    elif key in HARD or key == "priority":
        choices = {"distance": ("local", "open"), "priority": DIMENSIONS}.get(key)
        if not choices:
            choices = PROFILE_FIELDS[key]["allowed_values"]
        if value not in [s.lower() for s in choices]:
            raise ValueError("Please choose " + ", ".join(choices))
    return dict(preferenceKey=key, preferredValue=value, importance=importance,
                preferenceType=kind, flexibility="strict" if kind == "HARD_FILTER" else "flexible",
                source="Agent2", evidence=evidence, confirmed=False, updatedAt=now())


def extract(topic, text):
    original = text
    words = text.split(maxsplit=2)
    if len(words) == 3 and words[0].lower() in ("require", "change", "prefer"):
        key = next((k for k in TOPICS if k.lower() == words[1].lower()), "")
        return proposal(key, words[2].removeprefix("to "), "HARD_FILTER" if words[0].lower() == "require" else "SOFT_PREFERENCE")
    if len(words) == 2 and words[0].lower() == "remove":
        return proposal(next((k for k in TOPICS if k.lower() == words[1].lower()), ""), "remove")
    if topic == "distance":
        answer = text.lower()
        if answer in ("local only", "same city", "someone local"):
            text = "local"
        elif answer in ("open to long distance", "long distance"):
            text = "open"
    if topic in HARD:
        item = proposal(topic, text)
        item["evidence"] = original
        return item
    return proposal(topic, text)
