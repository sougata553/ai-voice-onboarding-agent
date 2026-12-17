import hashlib
import json
import re
from app.database.connection import now

# Positive vocabulary only. Private prose never goes to the embedding provider.
VOCAB = set("""travel travelling traveling adventure relaxed independent together hiking music
movies films cinema books reading art photography sports outdoors outdoor activities cooking
dancing gaming drawing writing yoga running swimming fitness exercise everyday often sometimes
never introvert introverted extrovert extroverted outgoing calm creative curious ambitious
kind kindness honest honesty trust loyal loyalty empathy respectful respect humor humour funny
independence family growth space supportive patient patience communication commitment long short
term relationship friends new serious casual partner daily weekly calls texts texting voice
notes listening advice affection quality time quiet social flexible spontaneous planning
adventurous caring compassionate thoughtful spontaneous optimistic empathetic romantic
banter playful wit lighthearted goofy lively small group groups nights ahead slow flow
intentional intentionally early morning night owl breather compromise gestures words""".split())
FILLER = set("i like love enjoy prefer a an and to with my partner in the is are of for me would".split())
SYNONYMS = {"traveling": "travel", "travelling": "travel", "calling": "calls",
            "call": "calls", "texting": "texts", "honest": "honesty", "kindness": "kind",
            "loyal": "loyalty", "humour": "humor", "adventurous": "adventure",
            "adventures": "adventure", "holidays": "holiday", "trips": "travel"}
VOCAB.add("holiday")
GROUPS = {
    "identity": ("hobbies", "personalityType", "humor", "socialEnergy"),
    "lifestyle": ("workout", "travelStyle", "routine", "planningStyle", "sleepRhythm"),
    "expectations": ("lookingFor", "relationshipValues", "datingPace"),
    "partner": ("partnerQualities", "partnerLifestylePreferences", "sharedActivities"),
    "communication": ("communication", "support", "affection", "space", "disagreementStyle"),
}


def tags(value):
    values = value if isinstance(value, list) else [value]
    result = set()
    for item in values:
        for phrase in re.split("[,;/]", str(item).lower()):
            words = [SYNONYMS.get(word, word)
                     for word in phrase.strip(" .!?").replace("-", " ").split()
                     if word not in FILLER]
            if words and set(words) <= VOCAB:
                result.update(words)
    return result


def build(profile, prefs):
    safe = {k: v["preferredValue"] for k, v in prefs.items()
            if v["preferenceType"] == "SOFT_PREFERENCE"}
    excluded = set()
    for key in ("name", "surname"):
        for word in str(profile.get(key) or "").split():
            excluded.update(tags(word))
    docs = {}
    for kind, fields in GROUPS.items():
        parts = []
        for field in fields:
            words = tags(safe.get(field, profile.get(field))) - excluded
            if words:
                parts.append(field + ": " + ", ".join(sorted(words)))
        if parts:
            docs[kind] = ". ".join(parts)
    return docs


def refresh(db, uid, service):
    version, data, enabled = db.one("""SELECT version,data,active*eligible*indexing
        FROM profiles JOIN consent USING(uid) WHERE uid=?""", uid)
    docs = build(json.loads(data)["profile"], db.prefs(uid)) if enabled else {}
    old = dict(db.run("SELECT kind,digest FROM documents WHERE uid=?", uid))
    hashes = {k: hashlib.sha256((service.version + v).encode()).hexdigest()
              for k, v in docs.items()}
    changed = [k for k in docs if hashes[k] != old.get(k)]
    vectors = service.batch([docs[k] for k in changed]) if changed else {}
    for k in old.keys() - docs.keys():
        db.run("DELETE FROM documents WHERE uid=? AND kind=?", uid, k)
    for kind, content in docs.items():
        meta = json.dumps(dict(userId=uid, documentId=f"{uid}:{kind}", documentType=kind,
                               profileVersion=version, embeddingVersion=service.version,
                               consentStatus="opted-in", updatedAt=now()))
        if kind not in changed:
            db.run("UPDATE documents SET metadata=? WHERE uid=? AND kind=?", meta, uid, kind)
            continue
        cast = "CAST(? AS vector)" if db.pg else "?"
        db.run(f"""INSERT INTO documents VALUES(?,?,?,?,?,{cast})
            ON CONFLICT(uid,kind) DO UPDATE SET content=excluded.content,metadata=excluded.metadata,
            digest=excluded.digest,embedding=excluded.embedding""",
               uid, kind, content, meta, hashes[kind], json.dumps(vectors[content]))
