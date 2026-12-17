import re

from app.language_manager import LANGUAGE_CHOICES, LANGUAGE_PATTERNS
from app.profile_schema import FIELD_ALIASES, empty_profile, normalize_field_value
from app.question_bank import BY_ID, QUESTIONS
from app.validate_profile import validate_profile


STOP = "I have stopped onboarding. No profile will be exported."
FINISH = "You can make corrections or say Review my profile."
SKIP = {"skip", "pass", "skip this", "prefer not to say", "i prefer not to say", "skip this question", "छोड़िए", "छोड़ दो", "छोड़ दीजिए", "स्किप", "বাদ দিন", "এড়িয়ে যান", "স্কিপ"}
SWITCH = set(LANGUAGE_CHOICES) | {p for patterns in LANGUAGE_PATTERNS.values() for p in patterns}


def height_cm(text):
    metric = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(cm|centimeters?|centimetres?|m|meters?|metres?)", text)
    if metric:
        return round(float(metric[1]) * (1 if metric[2].startswith("c") else 100))
    imperial = re.fullmatch(
        r"""(\d)\s*(?:feet|foot|ft|')\s*(?:(\d{1,2})\s*(?:inches|inch|in|")?)?""", text)
    if imperial and int(imperial[2] or 0) < 12:
        return round((12 * int(imperial[1]) + int(imperial[2] or 0)) * 2.54)
    return None


class Onboarding:
    def __init__(self):
        self.draft = empty_profile()
        self.status = {q.id: "pending" for q in QUESTIONS}
        self.stopped = False
        self.finished = False
        self.last_updates = []

    @property
    def current(self):
        if self.stopped or self.finished:
            return None
        return next((q for q in QUESTIONS if self.status[q.id] in
                     ("pending", "needs-clarification")), None)

    def prompt(self):
        if self.stopped:
            return STOP
        q = self.current
        if not q:
            return FINISH
        if self.status[q.id] == "needs-clarification":
            if q.id == 12:
                return "Could you please share your preferred age range, starting with the younger age, 18 or above?"
            if q.id == 6:
                return "Could you please share your height in centimetres?"
            return "Just to clarify, " + q.text[0].lower() + q.text[1:]
        return q.text

    def handle_control(self, text):
        word = text.lower().strip(" .!?।,")
        if self.stopped or word in SWITCH:
            return True
        if word in {"stop", "cancel", "stop onboarding", "रुकिए", "থামুন"}:
            self.stopped = True
            return True
        if word in {"finish", "finish early", "done", "बस", "শেষ"}:
            self.finished = True
            return True
        if self.current == BY_ID[2] and word not in SKIP:
            match = re.fullmatch(
                r"(?:(?:i am|i'm|i’m|my age is|मैं|मेरी उम्र|আমার বয়স|আমি) )?"
                r"(\d{1,3})(?: years? old| साल का हूँ| साल की हूँ| साल| বছর)?", word)
            if not match and word not in {"no", "unknown", "maybe", "yes"}:
                return False
            if not match or validate_profile({"age": int(match[1])}):
                self.status[2] = "needs-clarification"
            else:
                self.draft["profile"]["age"] = int(match[1])
                self.draft["evidence"]["age"] = match[1]
                self.draft["age_source"] = "self-reported"
                self.status[2] = "answered"
            return True
        if self.current == BY_ID[6]:
            cm = height_cm(word)
            if cm is not None:
                self.clear("heightCm")
                if validate_profile({"heightCm": cm}):
                    self.status[6] = "needs-clarification"
                    self.draft["needs_review"].append("heightCm")
                else:
                    self.status[6] = "answered"
                    self.draft["profile"]["heightCm"] = cm
                    self.draft["evidence"]["heightCm"] = text
                return True
        if word in SKIP and self.current:
            self.skip([self.current.id])
            return True
        if self.current and len(self.current.fields) == 1:
            field = self.current.fields[0]
            if field in FIELD_ALIASES:
                stripped = re.sub(
                    r"^(?:(?:i am|i'm|i’m)\s+)?(?:my gender is|interested in|looking for|i prefer|it's|it is)?\s*(?:a\s+|an\s+)?",
                    "",
                    word,
                )
                normalized = normalize_field_value(field, stripped)
                if normalized != stripped or stripped in FIELD_ALIASES[field]:
                    self.clear(field)
                    self.draft["profile"][field] = normalized
                    self.draft["evidence"][field] = text
                    self.status[self.current.id] = "answered"
                    return True
        return False

    def skip(self, ids):
        for i in sorted(ids):
            self.status[i] = "skipped"
            for field in BY_ID[i].fields:
                self.clear(field)
                self.draft["skipped_fields"].append(field)

    def clear(self, field):
        self.draft["profile"][field] = None
        self.draft["evidence"].pop(field, None)
        for key in ("needs_review", "skipped_fields"):
            if field in self.draft[key]:
                self.draft[key].remove(field)

    def apply(self, delta):
        if self.stopped:
            raise ValueError("Onboarding stopped")
        self.last_updates = []
        active = self.current
        profile = self.draft["profile"]
        for q in QUESTIONS:
            touched = False
            for field in q.fields:
                value = delta["profile"][field]
                unclear = field in delta["needs_review"]
                skipped = field in delta["skipped_fields"]
                if value is None and not unclear and not skipped:
                    continue
                if field == "age":
                    self.draft.pop("age_source", None)
                    if not skipped and not unclear:
                        unclear = bool(validate_profile({"age": value}) or not delta["evidence"].get(field))
                        if not unclear:
                            self.draft["age_source"] = "self-reported"
                prev = profile[field]
                touched = True
                self.clear(field)
                if skipped:
                    self.draft["skipped_fields"].append(field)
                elif unclear:
                    self.draft["needs_review"].append(field)
                else:
                    profile[field] = value
                    self.draft["evidence"][field] = delta["evidence"][field]
                    if (prev is not None and prev != value) or active is None or q.id != active.id:
                        self.last_updates.append((field, value))
            if not touched:
                continue
            if q.id == 12 and validate_profile(profile):
                for field in q.fields:
                    self.clear(field)
                    self.draft["needs_review"].append(field)
                self.last_updates = [(f, v) for f, v in self.last_updates if f not in q.fields]
            if any(f in self.draft["needs_review"] for f in q.fields):
                self.status[q.id] = "needs-clarification"
            elif any(profile[f] is not None for f in q.fields):
                self.status[q.id] = "answered"
                if q.id == 12 and any(profile[f] is None and f not in
                                      self.draft["skipped_fields"] for f in q.fields):
                    self.status[q.id] = "needs-clarification"
            else:
                self.status[q.id] = "skipped"
        if active and self.status[active.id] == "pending":
            self.status[active.id] = "needs-clarification"

    def context(self):
        question = self.prompt()
        if self.current:
            question += " Current fields: " + ", ".join(self.current.fields)
        if self.current == BY_ID[2]:
            question += " Accept only unambiguous exact current age, never estimates or thresholds."
        return {"role": "assistant", "text": question}
