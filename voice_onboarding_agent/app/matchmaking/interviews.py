"""Pair-specific interviews. Called inside a Store transaction."""
import difflib
import json
import re

from app.agent2.conversation import YES, NO, command, filler
from app.database.connection import now
from app.matchmaking.engine import norm
from app.rag.documents import tags

QUESTIONS = {
    "first date": ("What sounds best for a first date, coffee, a walk, or dinner?",
                   ("coffee", "walk", "dinner")),
    "conversation": ("What would you enjoy discussing most, music, books, movies, or travel?",
                     ("music", "books", "movies", "travel")),
    "communication": ("Between dates, would you prefer daily texts, calls, or voice notes?",
                      ("daily texts", "calls", "voice notes")),
    "distance": ("Would you prefer the same city or are you open to long distance?",
                 ("same city", "long distance")),
    "support": ("After a hard day, what helps most, listening, advice, or space?",
                ("listening", "advice", "space")),
    "disagreements": ("During a disagreement, do you prefer talking now or taking a break?",
                      ("talking now", "taking a break")),
    "weekends": ("What suits you best on weekends, staying in, going out, or a mix?",
                 ("staying in", "going out", "a mix")),
    "humor": ("What kind of humor clicks with you most, playful banter, dry wit, or goofy laughs?",
              ("playful banter", "dry wit", "goofy laughs")),
    "social energy": ("What feels like your ideal social vibe, quiet nights in, small group hangouts, or lively outings?",
                      ("quiet nights in", "small group hangouts", "lively outings")),
    "planning": ("When making plans together, do you prefer spontaneous ideas, planning ahead, or a mix?",
                 ("spontaneous", "planning ahead", "a mix")),
    "pace": ("What dating pace feels most natural to you, taking things slow, going with the flow, or moving intentionally?",
             ("taking things slow", "going with the flow", "moving intentionally")),
    "affection": ("How do you naturally show affection, through words, quality time, or thoughtful gestures?",
                  ("words", "quality time", "thoughtful gestures")),
    "travel": ("For a getaway together, do you prefer relaxing beaches, exploring cities, or nature trips?",
               ("relaxing beaches", "exploring cities", "nature trips")),
    "mornings": ("Are you more of an early bird, a night owl, or somewhere in between?",
                 ("early bird", "night owl", "somewhere in between")),
    "independence": ("In a relationship, do you prefer doing most things together, keeping plenty of solo time, or a balance?",
                     ("mostly together", "plenty of solo time", "a balance")),
    "spontaneity": ("For a Friday night, what sounds best: a planned dinner, a spontaneous adventure, or staying cozy at home?",
                    ("planned dinner", "spontaneous adventure", "cozy at home")),
}
ALIASES = {"a quiet cafe": "coffee", "a quiet café": "coffee", "a walk": "walk",
           "daily calls": "calls", "phone calls": "calls", "texting": "daily texts",
           "texts": "daily texts", "local": "same city", "open": "long distance",
           "open to long distance": "long distance", "reading": "books",
           "talk now": "talking now", "take a break": "taking a break",
           "banter": "playful banter", "playful": "playful banter",
           "sarcasm": "dry wit", "wit": "dry wit", "goofy": "goofy laughs", "silly": "goofy laughs",
           "quiet nights": "quiet nights in", "nights in": "quiet nights in",
           "small groups": "small group hangouts", "hangouts": "small group hangouts",
           "lively": "lively outings", "outings": "lively outings",
           "spontaneous ideas": "spontaneous", "plan ahead": "planning ahead",
           "planned": "planning ahead", "mix": "a mix",
           "slow": "taking things slow", "take it slow": "taking things slow",
           "flow": "going with the flow", "intentional": "moving intentionally",
           "words of affirmation": "words", "gestures": "thoughtful gestures",
           "beaches": "relaxing beaches", "beach": "relaxing beaches",
           "cities": "exploring cities", "city": "exploring cities",
           "nature": "nature trips", "mountains": "nature trips",
           "morning person": "early bird", "in between": "somewhere in between",
           "together": "mostly together", "solo time": "plenty of solo time", "balance": "a balance",
           "dinner": "planned dinner", "adventure": "spontaneous adventure", "cozy": "cozy at home",
           "text": "daily texts", "message": "daily texts", "messaging": "daily texts",
           "voice": "voice notes", "voice note": "voice notes", "audio": "voice notes",
           "same": "same city", "long": "long distance", "distance": "long distance",
           "talk": "talking now", "talking": "talking now", "break": "taking a break",
           "stay in": "staying in", "staying": "staying in", "go out": "going out", "going": "going out",
           "playful": "playful banter", "dry": "dry wit", "laughs": "goofy laughs",
           "quiet": "quiet nights in", "nights": "quiet nights in",
           "small group": "small group hangouts", "group": "small group hangouts",
           "planning": "planning ahead", "plan": "planning ahead",
           "slowly": "taking things slow", "intentional": "moving intentionally",
           "quality": "quality time", "time": "quality time", "thoughtful": "thoughtful gestures",
           "relaxing": "relaxing beaches", "exploring": "exploring cities",
           "early": "early bird", "morning": "early bird", "night": "night owl",
           "between": "somewhere in between", "solo": "plenty of solo time", "balanced": "a balance",
           "book": "books", "movie": "movies", "film": "movies", "films": "movies",
           "walking": "walk", "coffees": "coffee", "cafes": "coffee", "cafe": "coffee"}
WAIT = "No preliminary match yet. Say check again later. Your profile is saved."
PENDING = "Your answers are confirmed. I'll wait for the other interview before matching."


def topics_for(a, b):
    left, right = a[0], b[0]
    topics = [
        "first date", "conversation", "communication", "distance", "support",
        "humor", "social energy", "planning", "travel", "mornings",
    ]
    if not tags(left.get("relationshipValues")) & tags(right.get("relationshipValues")):
        topics[1] = "disagreements"
    if left.get("workout") != right.get("workout"):
        topics[0] = "weekends"
    if left.get("personalityType") and right.get("personalityType") and (
            set(left["personalityType"]) != set(right["personalityType"])):
        topics[6] = "affection"
    if (left.get("partnerLifestylePreferences") or "") != (right.get("partnerLifestylePreferences") or ""):
        topics[7] = "pace"
    if left.get("hobbies") and right.get("hobbies") and set(left["hobbies"]) != set(right["hobbies"]):
        topics[8] = "independence"
    if left.get("drinking") != right.get("drinking"):
        topics[9] = "spontaneity"
    if norm(left["location"]) != norm(right["location"]):
        topics.insert(0, topics.pop(topics.index("distance")))
    return topics


def enqueue(db, uid, other, score, a, b):
    topics = json.dumps(topics_for(a, b))
    for owner, peer in sorted(((uid, other), (other, uid))):
        db.run("""INSERT INTO interviews(uid,other,preliminary,topics,updated)
                  VALUES(?,?,?,?,?) ON CONFLICT(uid,other) DO NOTHING""",
               owner, peer, score, topics, now())


def assess(db, uid, other, a, b):
    rows = list(db.run("""SELECT answers,topics FROM interviews WHERE state='confirmed'
                        AND ((uid=? AND other=?) OR (uid=? AND other=?))""", uid, other, other, uid))
    if len(rows) != 2 or rows[0][1] != rows[1][1]:
        return None
    x, y = (json.loads(row[0]) for row in rows)
    topics = json.loads(rows[0][1])
    if any(set(data) != set(topics) for data in (x, y)):
        return None
    scores = []
    for topic in topics:
        if not x[topic] or not y[topic]:
            continue
        if topic == "distance":
            cities = [norm(p[0]["location"]) for p in (a, b)]
            if not all(cities):
                continue
            scores.append(cities[0] == cities[1] or x[topic] == y[topic] == "long distance")
        else:
            scores.append(x[topic] == y[topic])
    return (sum(scores) / len(scores), len(scores)) if scores else None


def report(results):
    if not results:
        return "No final recommendation right now."
    return " ".join(
        f"Compatibility score {r['score']} out of 100. {r['explanation']} Match room {r['roomId']} is ready so you can start talking."
        for r in results
    )


def _match_choice(cmd, text, choices):
    if text.strip().endswith("?"):
        return None
    stripped = re.sub(
        r"^(?:(?:i|id|i'd|we)\s+)?(?:prefer|like|would prefer|choose|pick|want|am|m|'m)?\s*"
        r"(?:(?:let's|lets)\s+(?:do|go with)|go with|my choice is|for me|usually|probably|definitely|maybe|more of)?\s*"
        r"(?:a\s+|an\s+|the\s+)?",
        "",
        cmd,
    ).strip()
    if stripped in choices:
        return stripped
    mapped = ALIASES.get(stripped)
    if mapped in choices:
        return mapped
    if re.search(r"\b(no|not|never|don't|dont|neither|depends)\b", cmd):
        return None
    ordinals = {"1": 0, "one": 0, "first": 0, "first one": 0, "option 1": 0, "option one": 0,
                "2": 1, "two": 1, "second": 1, "second one": 1, "option 2": 1, "option two": 1,
                "3": 2, "three": 2, "third": 2, "third one": 2, "option 3": 2, "option three": 2,
                "4": 3, "four": 3, "fourth": 3, "fourth one": 3, "option 4": 3, "option four": 3}
    if stripped in ordinals and ordinals[stripped] < len(choices):
        return choices[ordinals[stripped]]
    candidates = {opt: opt for opt in choices}
    for alias, target in ALIASES.items():
        if target in choices:
            candidates.setdefault(alias, target)
    matched = {
        target for phrase, target in candidates.items()
        if re.search(r"\b" + re.escape(phrase) + r"\b", cmd)
    }
    if len(matched) == 1:
        return next(iter(matched))
    if len(matched) > 1:
        return None
    words = [w for w in re.findall(r"[a-z]+", stripped) if len(w) >= 4]
    if words:
        vocab = list(candidates)
        fuzzy = set()
        for word in words:
            close = difflib.get_close_matches(word, vocab, n=1, cutoff=0.82)
            if close:
                fuzzy.add(candidates[close[0]])
        if len(fuzzy) == 1:
            return next(iter(fuzzy))
    return None


def interview(agent, text):
    db, uid, engine = agent.db, agent.uid, agent._matcher
    cmd = command(text)
    if filler(text):
        return ""
    flags = db.one("""SELECT active,eligible,indexing,matching FROM profiles
                      JOIN consent USING(uid) WHERE uid=?""", uid)
    if not flags:
        raise LookupError("Complete onboarding first")
    if not all(flags):
        return "An active adult profile and consent to indexing and matching are required."
    if cmd in ("open conversation", "start", "resume", "check again", "matches") or not db.one(
            "SELECT 1 FROM interviews WHERE uid=?", uid):
        engine.shortlist(uid)
    row = db.one("""SELECT other,topics,answers,state FROM interviews WHERE uid=?
                    AND state NOT IN ('confirmed','declined')
                    ORDER BY CASE WHEN state='queued' THEN 1 ELSE 0 END,
                    preliminary DESC, updated, other LIMIT 1""", uid)
    if cmd == "matches" or not row:
        results = engine.recommend(uid)
        if results:
            return report(results)
    if not row:
        if not db.one("SELECT 1 FROM interviews WHERE uid=?", uid):
            return WAIT
        if db.one("""SELECT 1 FROM interviews a JOIN interviews b ON a.uid=b.other AND a.other=b.uid
                     WHERE a.uid=? AND a.state='confirmed' AND b.state NOT IN ('confirmed','declined')""", uid):
            return PENDING
        return report([])
    other, raw, saved, state = row
    if db.pg:
        # Serialize both sides before applying a reply, including simultaneous confirmations.
        pair = json.dumps(sorted((uid, other)))
        db.run("SELECT pg_advisory_xact_lock(hashtextextended(?,1))", pair)
        current = db.one("SELECT other,topics,answers,state FROM interviews WHERE uid=? AND other=?",
                         uid, other)
        if current != row:
            return "The interview changed. Say resume to check again."
    topics, answers = json.loads(raw), json.loads(saved)

    def save(stage):
        db.run("UPDATE interviews SET answers=?,state=?,updated=? WHERE uid=? AND other=?",
               json.dumps(answers), stage, now(), uid, other)

    def prompt():
        for topic in topics:
            if topic not in answers:
                save("asking")
                return QUESTIONS[topic][0]
        if not any(answers.values()):
            answers.clear()
            save("paused")
            return "No answers saved. Say resume to try again or decline to leave this interview."
        save("review")
        summary = ". ".join(f"{key}: {answers[key] or 'skipped'}" for key in topics)
        return summary + ". Shall I save these preferences for this potential match?"

    if state == "queued" and cmd not in ("open conversation", "start", "resume", "matches", "check again", "repeat"):
        return "A new interview is ready. Say resume to begin."
    if state == "queued":
        return f"I found a potential match. {len(topics)} questions, in English. You can skip or pause. " + prompt()
    if cmd == "decline":
        db.run("""UPDATE interviews SET state='declined',answers='{}'
                  WHERE (uid=? AND other=?) OR (uid=? AND other=?)""", uid, other, other, uid)
        return "I've closed this interview."
    if cmd in ("stop", "pause"):
        save("paused")
        return "Paused. Say resume when ready."
    if cmd in ("open conversation", "resume", "start", "repeat", "matches", "review", "check again"):
        return prompt()
    if state == "paused":
        return "Say resume to continue."
    if cmd == "discard":
        answers.clear()
        return prompt()
    if cmd.startswith("change "):
        key = cmd[7:]
        if key in answers:
            del answers[key]
            return prompt()
        return "Say change followed by the topic, for example change communication."
    if state == "review":
        if cmd in YES | {"confirm preferences", "confirm preference"}:
            save("confirmed")
            peer = db.one("SELECT state FROM interviews WHERE uid=? AND other=?", other, uid)
            if not peer or peer[0] != "confirmed":
                return PENDING
            engine.recommend(other)
            return "Both interviews are complete. " + report(engine.recommend(uid))
        if cmd in NO:
            return "Say change followed by the topic or say discard to start again."
        return prompt()
    topic = next(k for k in topics if k not in answers)
    question, choices = QUESTIONS[topic]
    if cmd in ("skip", "no preference", "any", "either", "anything", "whatever",
               "doesn't matter", "doesnt matter", "don't mind", "dont mind"):
        answers[topic] = None
    else:
        value = _match_choice(cmd, text, choices)
        if value in choices:
            answers[topic] = value
        else:
            return "Please choose an option or say skip. " + question
    return prompt()
