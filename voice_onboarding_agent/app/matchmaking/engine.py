import json
import uuid
from collections import Counter

from app.database.connection import now
from app.rag.documents import tags
from app.rag.retrieval import candidate_scores
from itertools import batched

MIN_SCORE = 0.60
WEIGHTS = dict(values=25, qualities=20, goals=20, communication=15,
               lifestyle=10, interests=5, practical=5)
ALIASES = {"men": "man", "male": "man", "women": "woman", "female": "woman",
           "non-binary": "nonbinary", "non binary": "nonbinary"}
LABELS = {"values": "shared values", "qualities": "personality and preferred qualities",
          "goals": "relationship goals", "communication": "communication preferences",
          "lifestyle": "everyday habits", "interests": "shared interests",
          "practical": "distance preferences"}


def norm(v):
    return str(v or "").casefold().strip()


def gender(v):
    return ALIASES.get(norm(v), norm(v))


def accepts(a, b):
    p, prefs, rules = a
    q = b[0]
    interest = {gender(s) for s in norm(p["interestedIn"]).replace(" and ", ",").split(",")}
    target = gender(q["gender"])
    if target not in ("man", "woman", "nonbinary") or not (
            target in interest or interest & {"everyone", "all genders"}):
        return False
    if not (p["preferredAgeMin"] or 18) <= q["age"] <= (p["preferredAgeMax"] or 120):
        return False
    if (p["lookingFor"] or q["lookingFor"]) and p["lookingFor"] != q["lookingFor"]:
        return False
    if norm(p["dealBreakers"]) not in ("", "none", "no", "no deal breakers") and "dealBreakers" not in prefs:
        return False
    for key, value in rules.items():
        if key == "distance":
            if value == "local" and (not p["location"] or norm(p["location"]) != norm(q["location"])):
                return False
        elif norm(q.get(key)) != value:
            return False
    return True


def soft(user, key):
    item = user[1].get(key)
    if item:
        return item["preferredValue"] if item["preferenceType"] == "SOFT_PREFERENCE" else None
    return user[0].get(key)


def preference_tags(user, key):
    value = soft(user, key)
    if key == "firstDate":
        idea = norm(value).removeprefix("a ").removeprefix("an ")
        if idea in ("coffee", "coffee date", "cafe", "café", "quiet cafe", "quiet café"):
            return {"coffee"}
        if idea in ("walk", "park walk", "walk in the park"):
            return {"walk"}
    return tags(value)


def directional(a, b, semantic, weights):
    scores = {"goals": 1.0}
    factors = dict(weights)
    for dimension, pairs in {
        "values": [("relationshipValues", "relationshipValues")],
        "qualities": [("partnerQualities", "personalityType"), ("humor", "humor")],
        "communication": [(k, k) for k in ("communication", "support", "space", "affection",
                                          "disagreementStyle", "datingPace")],
        "lifestyle": [("travelStyle", "travelStyle"), ("routine", "routine"),
                      ("partnerLifestylePreferences", "routine"), ("socialEnergy", "socialEnergy"),
                      ("planningStyle", "planningStyle"), ("sleepRhythm", "sleepRhythm")],
        "interests": [("sharedActivities", "hobbies"), ("hobbies", "hobbies"),
                      ("firstDate", "firstDate"), ("dateConversation", "dateConversation")],
    }.items():
        parts = []
        for x, y in pairs:
            left, right = preference_tags(a, x), preference_tags(b, y)
            if left and right:
                importance = a[1].get(x, {}).get("importance", "Medium")
                factor = {"Low": .5, "Medium": 1, "High": 2}[importance]
                parts.append((len(left & right) / len(left), factor))
        if parts:
            scores[dimension] = sum(s*w for s, w in parts) / sum(w for _, w in parts)
            factors[dimension] *= sum(w for _, w in parts) / len(parts)
    for key in ("workout", "smoking", "drinking"):
        if key in a[1] and soft(a, key) and b[0][key]:
            scores["lifestyle"] = (scores.get("lifestyle", 1) * int(norm(b[0][key]) == soft(a, key)))
    distance = soft(a, "distance")
    if distance and a[0]["location"] and b[0]["location"]:
        scores["practical"] = float(distance == "open" or norm(a[0]["location"]) == norm(b[0]["location"]))
    priority = soft(a, "priority")
    if priority in factors:
        factors[priority] *= 2
    for dim, kind in (("communication", "communication"), ("interests", "identity"),
                      ("lifestyle", "lifestyle"), ("qualities", "partner")):
        if dim in scores and kind in semantic:
            scores[dim] = .8 * scores[dim] + .2 * semantic[kind]
    known = sum(factors[k] for k in scores)
    return sum(v*factors[k] for k, v in scores.items()) / known, known / sum(factors.values()), scores


class MatchmakingEngine:
    def __init__(self, db, service, weights=None):
        self.db, self.service = db, service
        self.weights = {**WEIGHTS, **(weights or {})}
        if set(self.weights) != set(WEIGHTS) or not all(0 < v <= 100 for v in self.weights.values()):
            raise ValueError("Invalid scoring weights")

    def _pool(self, uid):
        db = self.db
        fields = ("age", "gender", "interestedIn", "preferredAgeMin", "preferredAgeMax",
                  "location", "lookingFor", "dealBreakers", "hobbies", "personalityType",
                  "partnerQualities", "relationshipValues", "workout", "smoking", "drinking",
                  "partnerLifestylePreferences")
        projection = ",".join(
            f"'{k}',data::jsonb->'profile'->'{k}'" if db.pg else
            f"'{k}',json_extract(data,'$.profile.{k}')" for k in fields)
        fn = "json_build_object" if db.pg else "json_object"
        base = f"""SELECT uid,{fn}({projection}) FROM profiles JOIN consent USING(uid)
                  WHERE active=1 AND eligible=1 AND matching=1 AND indexing=1"""
        def load(key, data):
            rules = dict(db.run("SELECT topic,value FROM boundaries WHERE uid=?", key))
            profile = data if db.pg else json.loads(data)
            return profile, db.matching_prefs(key), rules
        owner = db.one(base + " AND uid=?", uid)
        if not owner:
            return
        a = load(*owner)
        rows = db.run(base + """ AND uid<>? AND uid NOT IN (
            SELECT other FROM blocks WHERE uid=? UNION SELECT uid FROM blocks WHERE other=?)""",
                      uid, uid, uid)
        for key, data in rows:
            b = load(key, data)
            if accepts(a, b) and accepts(b, a):
                yield a, key, b

    def diversity(self, uid):
        counts = {k: Counter() for k in ("travelStyle", "distance", "communication", "routine")}
        for _, _, b in self._pool(uid):
            for k in counts:
                v = soft(b, k)
                if v:
                    counts[k][v] += 1
        return {k for k, c in counts.items() if sum(c.values()) >= 10 and
                sum(n >= 3 for n in c.values()) >= 2}

    def _search(self, uid):
        for batch in batched(self._pool(uid), 128):
            scores = candidate_scores(self.db, uid, [row[1] for row in batch], self.service)
            for a, key, b in batch:
                yield a, key, b, scores[key]

    def preliminary(self, uid):
        """Private ranking inputs only. Never issue tokens during shortlisting."""
        for a, key, b, sem in self._search(uid):
            reverse = dict(sem)
            reverse.pop("partner", None)
            if "reversePartner" in sem:
                reverse["partner"] = sem["reversePartner"]
            x, cx, sx = directional(a, b, sem, self.weights)
            y, cy, sy = directional(b, a, reverse, self.weights)
            coverage = min(cx, cy)
            score = 2*x*y/(x+y)
            yield key, a, b, score, coverage, sx, sy, x, y

    def shortlist(self, uid):
        from app.matchmaking.interviews import enqueue
        eligible = self.preliminary(uid)
        for key, a, b, score, *_ in eligible:
            if score >= MIN_SCORE:
                enqueue(self.db, uid, key, score, a, b)

    def recommend(self, uid, limit=5):
        from app.agent3.coach import prepare_room
        from app.matchmaking.interviews import assess
        db = self.db
        for table in ("compatibility", "recommendations"):
            db.run(f"DELETE FROM {table} WHERE uid=?", uid)
        ranked = []
        for key, a, b, base, coverage, sx, sy, x, y in self.preliminary(uid):
            assessment = assess(db, uid, key, a, b)
            if assessment is None or base < MIN_SCORE:
                continue
            agreement, count = assessment
            # Each comparable topic can contribute six percent, up to 30%.
            weight = min(.30, .06 * count)
            score = (1 - weight) * base + weight * agreement
            if score < MIN_SCORE:
                continue
            reasons = [LABELS[d] for d in LABELS if min(sx.get(d, 0), sy.get(d, 0)) >= .75]
            user_a, user_b = sorted((uid, key))
            existing_room = db.one("SELECT room_id FROM match_rooms WHERE user_a=? AND user_b=?", user_a, user_b)
            room_id = existing_room[0] if existing_room else "match-" + uuid.uuid4().hex[:12]
            rounded_score = round(score*100, 1)
            db.run("""INSERT INTO match_rooms(room_id,user_a,user_b,score,state,created_at)
                      VALUES(?,?,?,?,'active',?) ON CONFLICT(user_a,user_b) DO UPDATE SET score=excluded.score""",
                   room_id, user_a, user_b, rounded_score, now())
            coach = prepare_room(db, room_id, user_a, user_b)
            token = uuid.uuid4().hex
            result = dict(recommendationId=token, roomId=room_id, score=rounded_score,
                          coverage=round(coverage, 3), confidence="limited" if coverage < .6 else "moderate",
                          explanation="Alignment on " + ", ".join(reasons[:3]) + ".",
                          reveal=coach["reveal"], icebreaker=coach["icebreaker"], dateIdea=coach["dateIdea"])
            ranked.append((score, key, result, dict(forward=x, reverse=y, preliminary=base, compared=count, final=score)))
        output = []
        for _, key, item, details in sorted(ranked, reverse=True)[:max(0, min(20, limit))]:
            db.run("INSERT INTO compatibility VALUES(?,?,?)", uid, key, json.dumps(details))
            db.run("INSERT INTO recommendations VALUES(?,?,?,?)", uid, key,
                   item["recommendationId"], json.dumps(item))
            output.append(item)
        return output
