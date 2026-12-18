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
           "walking": "walk", "coffees": "coffee", "cafes": "coffee", "cafe": "coffee",
           "apology": "an apology", "apologize": "an apology", "sorry": "an apology",
           "talk it out": "a conversation", "discussion": "a conversation",
           "changed": "changed behavior", "actions": "changed behavior", "change behavior": "changed behavior",
           "protect": "protect solo time", "need space": "protect solo time",
           "negotiate": "negotiate a routine", "routine": "negotiate a routine",
           "include": "include them more", "include them": "include them more",
           "family": "family approval", "parents": "family approval",
           "autonomy": "couple autonomy", "couple": "couple autonomy", "us": "couple autonomy",
           "middle ground": "compromise",
           "shared": "shared views", "same views": "shared views", "agree": "shared views",
           "debate": "welcome debate", "healthy debate": "welcome debate",
           "avoid": "avoid politics", "no politics": "avoid politics",
           "left": "progressive", "liberal": "progressive",
           "center": "moderate", "centrist": "moderate",
           "right": "conservative", "traditional": "conservative",
           "other": "another outlook", "independent": "another outlook",
           "reassurance": "lean in for reassurance", "lean in": "lean in for reassurance",
           "alone": "process alone", "pull back": "process alone",
           "talk through": "talk it through", "calmly": "talk it through",
           "slowly": "slowly over time", "over time": "slowly over time",
           "deep": "deep conversations", "conversations": "deep conversations",
           "consistent": "consistent actions", "actions": "consistent actions",
           "career": "career ambitions", "ambitions": "career ambitions",
           "lifestyle": "lifestyle pace", "family plans": "family plans", "kids": "family plans"}
WAIT = "No preliminary match yet. Say check again later. Your profile is saved."
PENDING = "Your answers are confirmed. I'll wait for the other interview before matching."


# Keep the original question bank for interviews already in progress.
QUESTIONS.update({
    "repair": ("After an argument, what helps you reconnect most, an apology, a conversation, or changed behavior?",
               ("an apology", "a conversation", "changed behavior")),
    "boundaries": ("If your partner wants more time together than you do, how would you handle it, protect solo time, negotiate a routine, or include them more?",
                   ("protect solo time", "negotiate a routine", "include them more")),
    "values": ("If family expectations clash with a decision you made together, what comes first, family approval, couple autonomy, or compromise?",
               ("family approval", "couple autonomy", "compromise")),
    "political fit": ("Optional for matching. When political views differ, do you need shared views, welcome debate, or prefer to avoid politics? Say skip to leave politics out.",
                      ("shared views", "welcome debate", "avoid politics")),
    "politics": ("Optional. Which outlook would you like stored for this comparison, progressive, moderate, conservative, or another outlook? Say skip to keep it private.",
                 ("progressive", "moderate", "conservative", "another outlook")),
    "attachment": ("When you're stressed in a relationship, do you tend to lean in for reassurance, process alone, or talk it through?",
                   ("lean in for reassurance", "process alone", "talk it through")),
    "trust": ("How do you build trust with someone new, slowly over time, through deep conversations, or through consistent actions?",
              ("slowly over time", "deep conversations", "consistent actions")),
    "future": ("When thinking about the next few years, what matters most to align on early, career ambitions, lifestyle pace, or family plans?",
               ("career ambitions", "lifestyle pace", "family plans")),
})


def topics_for(a, b):
    topics = ["support", "repair", "communication", "distance", "boundaries",
              "values", "attachment", "trust", "future", "political fit", "politics"]
    if norm(a[0]["location"]) != norm(b[0]["location"]):
        topics.insert(0, topics.pop(3))
    return topics


def personalized(topic, profile, answers):
    values = tags(profile.get("relationshipValues"))
    traits = [str(t).lower() for t in (profile.get("personalityType") or [])]
    city = profile.get("location")
    job = profile.get("profession")
    hobbies = [str(h) for h in (profile.get("hobbies") or [])]

    if topic == "support":
        value = next((v for v in ("trust", "respect", "honesty", "loyalty", "kindness", "empathy") if v in values), None)
        trait = next((t for t in ("introvert", "introverted", "calm", "extrovert", "extroverted", "curious", "creative") if t in traits), None)
        bits = []
        if value:
            bits.append(f"you value {value}")
        if trait:
            bits.append(f"describe yourself as {trait}")
        intro = f"Since {' and '.join(bits)}, " if bits else ""
        context = f"after a hard day as a {job}" if job else "when you come home overwhelmed"
        return f"{intro}imagine {context}. What helps you feel emotionally understood most, listening, advice, or space?"

    if topic == "repair":
        intro = {
            "space": "Once you've had time alone to cool down, ",
            "listening": "Once you feel heard, ",
            "advice": "After talking through solutions, ",
        }.get(answers.get("support"), "")
        return intro + "what repairs a disagreement best for you, an apology, a conversation, or changed behavior?"

    if topic == "distance":
        if city:
            return f"Since you're based in {city}, would you prefer the same city or are you open to long distance?"
        return QUESTIONS[topic][0]

    if topic == "communication":
        if answers.get("distance") == "long distance":
            return "Imagine living apart for months. What keeps emotional closeness strongest, daily texts, calls, or voice notes?"
        if city:
            return f"Even in {city}, between dates what keeps you feeling closest, daily texts, calls, or voice notes?"
        return QUESTIONS[topic][0]

    if topic == "boundaries":
        parts = []
        if answers.get("communication"):
            parts.append(f"You chose {answers['communication']}")
        if answers.get("support") == "space":
            parts.append("you recharge with space")
        if hobbies:
            parts.append(f"you enjoy {hobbies[0].lower()}")
        if parts:
            lead = parts[0] + (" and " + " and ".join(parts[1:]) if len(parts) > 1 else "")
            return f"{lead}. If your partner wants more time together than you do, how would you handle it, protect solo time, negotiate a routine, or include them more?"
        return QUESTIONS[topic][0]

    if topic == "values":
        goal = norm(profile.get("lookingFor"))
        faith = profile.get("religiousBeliefs")
        if "long-term" in goal and faith:
            return f"Thinking about a long-term relationship alongside your {faith.lower()} background, if family expectations clash with a decision you made together, what comes first, family approval, couple autonomy, or compromise?"
        if "long-term" in goal:
            return "Thinking about the long-term relationship you want, if family expectations clash with a decision you made together, what comes first, family approval, couple autonomy, or compromise?"
        return QUESTIONS[topic][0]

    if topic == "political fit":
        if answers.get("values") == "couple autonomy":
            return "Optional for matching. You prioritized couple autonomy—when political views differ, do you need shared views, welcome debate, or prefer to avoid politics? Say skip to leave politics out."
        if "honesty" in values or "respect" in values:
            return "Optional for matching. Since honesty and respect matter to you, when political views differ, do you need shared views, welcome debate, or prefer to avoid politics? Say skip to leave politics out."
        return QUESTIONS[topic][0]

    if topic == "politics":
        fit = answers.get("political fit")
        if fit == "shared views":
            return "Optional. Since shared political views matter to you, which outlook fits you best, progressive, moderate, conservative, or another outlook? Say skip to keep it private."
        if fit == "welcome debate":
            return "Optional. Since you welcome political debate, which outlook reflects where you stand, progressive, moderate, conservative, or another outlook? Say skip to keep it private."
        return QUESTIONS[topic][0]

    if topic == "attachment":
        if answers.get("support") == "space":
            return "You mentioned needing space when overwhelmed. When relationship stress hits, do you tend to lean in for reassurance, process alone, or talk it through?"
        return QUESTIONS[topic][0]

    if topic == "trust":
        if "trust" in values or "honesty" in values:
            return "Since trust and honesty matter to you, how do you build trust with someone new, slowly over time, deep conversations, or consistent actions?"
        return QUESTIONS[topic][0]

    if topic == "future":
        if job:
            return f"Balancing your work as a {job} with a relationship, what matters most to align on early, career ambitions, lifestyle pace, or family plans?"
        return QUESTIONS[topic][0]

    return QUESTIONS[topic][0]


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
        if topic == "politics":
            if "shared views" not in (x.get("political fit"), y.get("political fit")):
                continue
            if "another outlook" in (x[topic], y[topic]):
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
    return "Your best available match. " + " ".join(
        f"Compatibility score {r['score']} out of 100. {r['explanation']} Match room {r['roomId']} is ready so you can start talking."
        for r in results[:1]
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

    profile = json.loads(db.one("SELECT data FROM profiles WHERE uid=?", uid)[0])["profile"]

    def prompt():
        for topic in topics:
            if topic not in answers:
                if topic == "politics" and answers.get("political fit") in (None, "avoid politics"):
                    answers[topic] = None
                    continue
                save("asking")
                return personalized(topic, profile, answers)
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
        return (f"A preliminary match is found! I'll ask you up to {len(topics)} questions in English. "
                "Your answers stay private for comparison, and you can say skip, pause, or decline. ") + prompt()
    if cmd == "decline":
        db.run("""UPDATE interviews SET state='declined',answers='{}'
                  WHERE (uid=? AND other=?) OR (uid=? AND other=?)""", uid, other, other, uid)
        return "I've closed this interview."
    if cmd in ("stop", "pause"):
        save("paused")
        return "Paused. Say resume when ready."
    if cmd == "open conversation" and state in ("asking", "paused"):
        return "A preliminary match is ready for you. Continuing your interview. " + prompt()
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
            if key == "political fit":
                answers.pop("politics", None)
            return prompt()
        return "Say change followed by the topic, for example change communication."
    if state == "review":
        if cmd in YES | {"confirm preferences", "confirm preference"}:
            save("confirmed")
            peer = db.one("SELECT state FROM interviews WHERE uid=? AND other=?", other, uid)
            more = db.one("SELECT 1 FROM interviews WHERE uid=? AND state='queued'", uid)
            if more:
                if peer and peer[0] == "confirmed":
                    engine.recommend(other)
                    engine.recommend(uid)
                return "Saved. Another preliminary match is ready. " + interview(agent, "resume")
            if not peer or peer[0] != "confirmed":
                return PENDING
            engine.recommend(other)
            return "Both interviews are complete. " + report(engine.recommend(uid))
        if cmd in NO:
            return "Say change followed by the topic or say discard to start again."
        return prompt()
    topic = next(k for k in topics if k not in answers)
    question, choices = personalized(topic, profile, answers), QUESTIONS[topic][1]
    if cmd in ("skip", "no preference", "any", "either", "anything", "whatever",
               "doesn't matter", "doesnt matter", "don't mind", "dont mind"):
        answers[topic] = None
    else:
        if topic in ("politics", "political fit"):
            value = cmd.removeprefix("i am ").removeprefix("i prefer ")
        else:
            value = _match_choice(cmd, text, choices)
        if value in choices:
            answers[topic] = value
        else:
            return "Please choose an option or say skip. " + question
    return prompt()
