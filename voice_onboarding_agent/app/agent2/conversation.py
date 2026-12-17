"""Conversational phrases shared by the text and voice adapters."""
import re

from app.agent2.preferences import proposal

ALIASES = {
    "skip": {"skip this", "skip it", "next question", "let's skip this", "i'd rather not say",
             "i prefer not to say", "can we skip this", "let's move on", "pass"},
    "pause": {"let's pause", "let's take a break", "can we do this later", "pause for now"},
    "resume": {"let's continue", "continue", "go on", "i'm back"},
    "repeat": {"say that again", "could you repeat that", "what was the question"},
    "matches": {"show me my matches", "show my matches", "who would you recommend"},
    "finish": {"i'm done", "that's all for now", "let's finish"},
    "discard": {"forget that", "cancel that", "never mind", "don't save that"},
    "boundaries complete": {"that's my only boundary", "that's my only deal breaker"},
}
YES = {"yes", "yeah", "yep", "yes please", "yes that's right", "that's right", "that's correct",
       "yes that's correct", "yes exactly", "exactly", "yes save it", "save it", "yes please save it"}
NO = {"no", "nope", "not quite", "that's not right", "no that's wrong", "no that's not right"}
LABELS = {
    "dateConversation": "conversation on a date", "firstDate": "first date", "weekendDestination": "weekend getaway",
    "partnerQualities": "qualities in a partner", "relationshipValues": "relationship values",
    "travelStyle": "travel", "sharedActivities": "things to do together",
    "partnerLifestylePreferences": "a partner's habits", "dealBreakers": "boundaries",
    "communication": "keeping in touch", "distance": "distance", "priority": "top priority",
    "support": "emotional support", "space": "personal space", "affection": "showing affection",
    "routine": "weekend routine", "humor": "sense of humor", "socialEnergy": "social energy",
    "disagreementStyle": "handling disagreements", "datingPace": "dating pace",
    "planningStyle": "planning style", "sleepRhythm": "daily rhythm",
    "additional": "other preferences",
}
RULES = {
    ("smoking", "no"): "someone who doesn't smoke",
    ("smoking", "yes"): "someone who smokes",
    ("smoking", "occasionally"): "someone who smokes occasionally",
    ("drinking", "no"): "someone who doesn't drink alcohol",
    ("drinking", "yes"): "someone who drinks alcohol",
    ("drinking", "occasionally"): "someone who drinks occasionally",
    ("distance", "local"): "someone in your city",
}


def filler(text):
    words = re.findall(r"[^\W_]+", text.casefold())
    # Ignore standalone reactions, but keep answers like "Oh wow, a quiet cafe".
    return not words or all(
        re.fullmatch(r"o+h+|uh+|um+|h+m+|ah+|er+|mm+|wo+w+|wo+ah+|who+a+|wo+w+za", word)
        for word in words
    )


def greeting(text):
    """Match a whole greeting or microphone check, never an answer after it."""
    words = " ".join(re.findall(r"[^\W_]+", text.casefold()))
    return bool(re.fullmatch(
        r"(?:(?:hello+|hi+|hey+|good morning|good evening|good afternoon)"
        r"(?: there| simran| again)? ?)*(?:can you hear me|are you there|"
        r"can you hear me now|is this working|how are you)?", words
    ) and words)


def command(text):
    word = " ".join(text.lower().replace("’", "'").replace(",", " ").split()).strip(" .!?")
    return next((key for key, phrases in ALIASES.items() if word in phrases), word)


def strict(item, previous):
    return any(p and p["preferenceType"] == "HARD_FILTER" for p in (item, previous))


def preview(item, previous):
    key, value = item["preferenceKey"], item["preferredValue"]
    label = LABELS.get(key, key)
    if item["preferenceType"] == "HARD_FILTER":
        description = RULES.get((key, value), f"someone who exercises {value}")
        return (f"Should I only suggest {description}? "
                "If that's a firm rule, say yes, make that a rule.")
    if strict(item, previous):
        change = f"keep {value} as a preference" if value else "leave it open"
        return f"Should I remove your rule about {label} and {change}? Say yes, remove the rule."
    if key == "dealBreakers" and value:
        return "Do the rules we've saved cover all the boundaries you mentioned earlier?"
    if value is None:
        return f"Should I leave your choice about {label} open?"
    if key == "distance":
        if value == "open":
            return "So you're open to a long-distance relationship. Is that right?"
        return "So you'd prefer someone in your city. Is that right?"
    if key == "priority":
        return f"Should I give {value} the most weight when looking for matches?"
    if (key, value) in RULES:
        return f"You'd prefer {RULES[key, value]}, but you're flexible. Is that right?"
    if key == "travelStyle" and value.endswith(("holidays", "vacations", "trips")) and value.startswith(("i prefer ", "i like ", "i love ")):
        return f"So you prefer {value.split(maxsplit=2)[2]}. Did I get that right?"
    if key == "travelStyle" and value in ("relaxed", "independent", "adventurous"):
        return f"So you prefer {value} trips. Did I get that right?"
    if key == "communication" and value in ("daily calls", "daily texts", "calls", "texts", "voice notes"):
        return f"So you'd prefer {value} to stay in touch. Is that right?"
    if key == "weekendDestination":
        return f"Would you like me to remember {value} as a getaway idea?"
    if key == "firstDate":
        return f"Does this sound right for a first date — {value}?"
    if item["source"] == "Agent2-voice":
        return f"Would you like me to remember {value} as your preference for {label}?"
    quote = item["evidence"].rstrip(".!?")
    return f'“{quote}” — did I get that right?'


def interpret(topic, text):
    """Only normalize clear statements. Preserve original evidence for review."""
    phrase = command(text)
    phrase = re.sub(r"^(?:(?:no|actually|sorry|i meant|i mean|on second thought) )+", "", phrase)
    if re.fullmatch(r"(?:i (?:won't|wouldn't|can't|don't want to) date (?:a smoker|smokers|someone who smokes)|smoking is a deal ?breaker(?: for me)?|no smokers)", phrase):
        return proposal("smoking", "no", "HARD_FILTER")
    if re.fullmatch(r"(?:i (?:won't|wouldn't|can't) date someone who drinks|drinking is a deal ?breaker(?: for me)?)", phrase):
        return proposal("drinking", "no", "HARD_FILTER")
    if phrase in ("i only want to date someone in my city", "same city only"):
        return proposal("distance", "local", "HARD_FILTER")
    if phrase in ("i'm open to long distance", "i'm open to a long distance relationship",
                  "long distance works for me", "i don't mind long distance", "long distance is fine"):
        return proposal("distance", "open")
    if phrase in ("i prefer someone nearby", "i'd prefer someone local", "i prefer someone local",
                  "i'd rather date someone in my city", "someone in my city"):
        return proposal("distance", "local")
    if phrase in ("either is fine", "i don't mind", "i have no preference", "anything is fine"):
        return proposal(topic, "no preference")
    if re.fullmatch(r"(?:i |i'd |i would )?(?:prefer |like |love |rather )?(?:a )?(?:phone )?(?:call|calls|talking on the phone) (?:daily|every day|every night|once a day)", phrase):
        return proposal("communication", "daily calls")
    if re.fullmatch(r"(?:i |i'd |i would )?(?:prefer |like |love |rather )?(?:texts?|texting|message|messages) (?:daily|every day|once a day)", phrase):
        return proposal("communication", "daily texts")
    if re.fullmatch(r"(?:i |i'd |i would )?(?:prefer |like |love )?(?:relaxed|relaxing|laid-back) (?:trips|vacations|holidays)", phrase):
        return proposal("travelStyle", phrase)
    if phrase in ("i prefer texting", "i'd rather text", "texting", "texts instead"):
        return proposal("communication", "texts")
    if phrase in ("i prefer calls", "i'd rather call", "calls instead"):
        return proposal("communication", "calls")
    return None

def explain(topic):
    examples = {
        "travelStyle": "Would you enjoy exploring all day, taking it easy, or a bit of both?",
        "communication": "For example, would you enjoy a quick text each day or a longer call now and then?",
        "distance": "Would you be comfortable dating someone who lives in another city?",
        "partnerQualities": "Think of someone you get along with. What do you appreciate about them?",
        "relationshipValues": "What makes a relationship feel right to you, like trust or independence?",
        "priority": "Would you put shared values, personality, or something else first?",
        "humor": "For example, playful banter, dry wit, or lighthearted goofy humor.",
        "socialEnergy": "For example, quiet nights in, small friend groups, or lively outings.",
        "disagreementStyle": "For example, talking things out right away or taking a breather first.",
        "datingPace": "For example, taking things slow, going with the flow, or dating intentionally.",
        "planningStyle": "For example, planning ahead, spontaneous ideas, or a mix of both.",
        "sleepRhythm": "For example, early mornings, late nights, or a flexible schedule.",
    }
    return examples.get(topic, "What's one thing you'd like me to keep in mind about " +
                        LABELS.get(topic, topic or "your preferences") + "?")
