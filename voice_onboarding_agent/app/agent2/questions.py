from app.rag.documents import tags

# The conversational round uses the same persisted topics as adaptive sessions.
PRE_MATCH = ("firstDate", "dateConversation", "communication", "distance", "support")

OPENERS = {
    "weekendDestination": "Hey! I remember you mentioned travelling. If you could get away this weekend, where would you go?",
    "firstDate": "Hi, I'm Simran. What would you enjoy on a first date, like coffee, a walk, or something else?",
}

TOPICS = {
    **{key: (0, question) for key, question in OPENERS.items()},
    "dealBreakers": (15, "Which firm boundary should we clarify first?"),
    "partnerQualities": (9, "When you meet someone new, what qualities do you notice first?"),
    "relationshipValues": (8, "What value would you most like to share with a partner?"),
    "dateConversation": (0, "What would you love to talk about on a first date?"),
    "communication": (7, "Between dates, would you prefer daily texts, phone calls, voice notes, or something else?"),
    "distance": (6, "Would you prefer someone local or are you open to long distance?"),
    "support": (5, "After a difficult day, would you prefer listening, advice, space, or another kind of support?"),
    "space": (4, "How much time to yourself feels right in a relationship?"),
    "affection": (4, "How do you like a partner to show affection?"),
    "routine": (4, "What does a good weekend together look like?"),
    "travelStyle": (8, "You mentioned travel. What kind of trips do you enjoy most?"),
    "sharedActivities": (5, "Which activities would you most enjoy sharing on a date?"),
    "priority": (6, "When you think about a good match, what matters most to you?"),
    "smoking": (0, "What smoking habit would be acceptable in a partner?"),
    "drinking": (0, "What drinking habit would be acceptable in a partner?"),
    "workout": (0, "How often would you like a partner to exercise?"),
    "partnerLifestylePreferences": (3, "Which everyday habits would you like to share?"),
    "career": (3, "What balance between career and time together would suit you?"),
    "food": (2, "What food habits would you like to share?"),
    "traditions": (2, "Are there family traditions you would like to share?"),
    "humor": (6, "What kind of humor or banter makes you feel on the same wavelength with someone?"),
    "socialEnergy": (6, "What social energy feels most comfortable for you, quiet nights in, small groups, or lively outings?"),
    "disagreementStyle": (6, "When you and a partner disagree, do you prefer talking it through right away or taking a breather first?"),
    "datingPace": (5, "What dating pace feels right for you, taking things slow, going with the flow, or moving intentionally?"),
    "planningStyle": (5, "Do you prefer planning dates ahead, keeping things spontaneous, or a mix of both?"),
    "sleepRhythm": (4, "Are you more of an early bird, a night owl, or flexible with your daily rhythm?"),
    "additional": (1, "What else would help us understand your preferences?"),
}


class AdaptiveQuestionEngine:
    def __init__(self, weights=None, limit=5):
        self.weights = weights or {}
        self.limit = limit

    def opening(self, context):
        pending = context["pending"]
        if context["state"] in ("PAUSED", "COMPLETED"):
            return None
        if pending and pending not in ("weekendDestination", "travelStyle", "communication"):
            return None
        known = set(context["preferences"]) | set(context["history"]) | set(context["skipped"])
        if "firstDate" in known or "sharedActivities" in known:
            return None
        if not context["profile"].get("partnerQualities") and "partnerQualities" not in known:
            return "partnerQualities"
        return "firstDate"

    def choose(self, context, diversity=()):
        p, prefs = context["profile"], context["preferences"]
        if context["pending"]:
            return context["pending"]
        if context["turns"] >= self.limit:
            return None
        known = set(prefs) | set(context["history"]) | set(context["skipped"])
        if "firstDate" in known:
            boundary = str(p.get("dealBreakers") or "").strip().casefold()
            if boundary not in ("", "none", "no", "no deal breakers") and "dealBreakers" not in known:
                return "dealBreakers"
            for key in PRE_MATCH[1:]:
                if key == "dateConversation" and "firstDate" not in prefs:
                    continue
                if key not in known:
                    return key
        travel = tags(p.get("hobbies")) & {"travel", "traveling", "travelling"}
        if ("weekendDestination" in prefs and "travelStyle" not in prefs
                and "travelStyle" not in context["history"] and travel):
            return "travelStyle"
        scores = {}
        for key, (base, _) in TOPICS.items():
            if key in OPENERS or key in prefs or key in context["skipped"] or key in context["history"]:
                continue
            if key in ("smoking", "drinking", "workout", "traditions", "food", "additional"):
                continue
            if key == "travelStyle" and not travel:
                continue
            if key == "dealBreakers":
                if not p.get(key) or str(p[key]).lower() in ("none", "no", "no deal breakers"):
                    continue
            elif p.get(key) and str(p[key]).lower() not in ("maybe", "unsure", "not sure", "unknown"):
                continue
            score = self.weights.get(key, base) - context["turns"] * 0.8
            if key in context["unclear"] or p.get(key):
                score += 6
            if key in diversity:
                score += 5
            if travel and key == "travelStyle" and "firstDate" not in context["history"]:
                score += 3
            if key == "sharedActivities" and p.get("hobbies"):
                score += 2
            if key == "priority" and not (prefs or p.get("partnerQualities")):
                continue
            if score >= 3:
                scores[key] = score
        return max(scores, key=scores.get) if scores else None

    def render(self, key, context):
        if key == "dateConversation":
            idea = context["preferences"]["firstDate"].get("preferredValue") or ""
            if "café" in idea or "cafe" in idea or "coffee" in idea:
                return "What could you imagine chatting about for hours over coffee?"
        if key == "travelStyle" and "weekendDestination" in context["preferences"]:
            return "On a trip like that, would you enjoy exploring together or having some time to yourself too?"
        if key == "communication":
            if any(d["documentType"] == "expectations" and "independence" in d["content"]
                   for d in context["documents"]):
                return "How often would you like to check in while keeping time for yourself?"
            if context["preferences"].get("distance", {}).get("preferredValue") == "open":
                return "When you're apart, how would you like to stay connected?"
        if key == "travelStyle" and "distance" in context["preferences"]:
            return "When travelling, would you like to explore together or take independent trips?"
        if key == "partnerQualities" and context["profile"].get("partnerQualities"):
            return "Could you narrow that down to one quality that really matters?"
        if key == "sharedActivities" and context["profile"].get("hobbies"):
            return "Which of your hobbies would you most enjoy sharing on a date?"
        if key == "dealBreakers":
            return "You mentioned a boundary earlier. What's one thing you wouldn't compromise on?"
        return TOPICS[key][1]
