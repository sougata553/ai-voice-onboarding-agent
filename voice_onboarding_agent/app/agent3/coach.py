"""Post-match connection coach (Agent 3): reveal, icebreakers, date ideas, and feedback."""
import json
import re
import uuid

from app.agent2.conversation import command, filler
from app.database.connection import now
from app.matchmaking.engine import MatchmakingEngine, norm
from app.rag.documents import refresh, tags
from app.rag.embedding_service import EmbeddingService

WARMUP_QUESTIONS = (
    "First warm-up: what is one small thing that always makes your week better?",
    "Second warm-up: if you both had a free Sunday afternoon, what would you pick first?",
    "Last warm-up: what is one topic you could talk about for hours?",
)


def _load_pair_context(db, user_a, user_b):
    profiles = {}
    for uid in (user_a, user_b):
        row = db.one("SELECT data FROM profiles WHERE uid=?", uid)
        profiles[uid] = json.loads(row[0])["profile"] if row else {}
    answers = {}
    rows = db.run(
        """SELECT uid, answers FROM interviews
           WHERE state='confirmed' AND ((uid=? AND other=?) OR (uid=? AND other=?))""",
        user_a, user_b, user_b, user_a,
    )
    for uid, raw in rows:
        answers[uid] = json.loads(raw)
    return profiles, answers


def _shared_highlights(profiles, answers, user_a, user_b):
    pa, pb = profiles[user_a], profiles[user_b]
    aa, ab = answers.get(user_a, {}), answers.get(user_b, {})
    shared = []
    for topic, label in (
        ("support", "emotional support style"),
        ("repair", "conflict repair"),
        ("communication", "communication rhythm"),
        ("values", "family and couple values"),
        ("attachment", "handling stress together"),
        ("trust", "building trust"),
        ("future", "future priorities"),
    ):
        va, vb = aa.get(topic), ab.get(topic)
        if va and vb and va == vb:
            shared.append((topic, va, label))
    common_values = sorted(tags(pa.get("relationshipValues")) & tags(pb.get("relationshipValues")))
    common_hobbies = sorted(tags(pa.get("hobbies")) & tags(pb.get("hobbies")))
    city_a, city_b = pa.get("location"), pb.get("location")
    same_city = city_a if city_a and city_b and norm(city_a) == norm(city_b) else None
    return shared, common_values, common_hobbies, same_city


def prepare_room(db, room_id, user_a, user_b):
    """Build and store a warm reveal, icebreaker, and first-date idea for a matched room."""
    profiles, answers = _load_pair_context(db, user_a, user_b)
    shared, common_values, common_hobbies, same_city = _shared_highlights(profiles, answers, user_a, user_b)

    reasons = []
    if common_values:
        reasons.append(f"shared values around {', '.join(common_values[:2])}")
    for _, val, label in shared[:2]:
        reasons.append(f"aligned {label} ({val})")
    if not reasons:
        reasons.append("compatible relationship goals and personal rhythm")
    reveal = f"Why you matched: you both bring {' and '.join(reasons[:2])}."

    if common_hobbies:
        topic = common_hobbies[0]
        icebreaker = (
            f"You both enjoy {topic}! Ask each other: what is your favorite memory or go-to recommendation around {topic}?"
        )
    elif shared:
        _, val, _ = shared[0]
        icebreaker = (
            f"You both aligned on {val}. Break the ice by sharing what a great weekend together looks like for you."
        )
    else:
        icebreaker = "Break the ice: what is one small thing that made you smile this week?"

    comm_a = answers.get(user_a, {}).get("communication")
    if same_city:
        if comm_a == "calls":
            date_idea = f"Try a relaxed 15-minute voice call first, then meet for coffee in {same_city}."
        else:
            date_idea = f"Meet for a low-pressure coffee or walk in a quiet neighborhood spot in {same_city}."
    else:
        date_idea = "Start with a 20-minute video or voice coffee date together from your cities."

    db.run(
        """INSERT INTO match_icebreakers(room_id,reveal,icebreaker,date_idea,created_at)
           VALUES(?,?,?,?,?) ON CONFLICT(room_id) DO NOTHING""",
        room_id, reveal, icebreaker, date_idea, now(),
    )
    return dict(roomId=room_id, reveal=reveal, icebreaker=icebreaker, dateIdea=date_idea)


class Agent3:
    """Post-match connection coach bound to a verified user subject."""

    def __init__(self, db, subject, embeddings=None):
        if not re.fullmatch(r"[a-zA-Z0-9:_-]{1,128}", subject):
            raise ValueError("Stable opaque account ID required")
        self.db = db
        self.uid = subject
        self.service = embeddings or EmbeddingService()
        self._matcher = MatchmakingEngine(db, self.service)
        self._warmup_step = {}
        self._awaiting_reason = set()

    def _verify_room(self, room_id):
        row = self.db.one(
            """SELECT room_id,user_a,user_b,score,state FROM match_rooms
               WHERE room_id=? AND (user_a=? OR user_b=?)""",
            room_id, self.uid, self.uid,
        )
        if not row:
            raise LookupError("Match room not found")
        return row

    def summary(self, room_id):
        rid, user_a, user_b, score, state = self._verify_room(room_id)
        coach_row = self.db.one(
            "SELECT reveal,icebreaker,date_idea FROM match_icebreakers WHERE room_id=?", rid
        )
        if not coach_row:
            info = prepare_room(self.db, rid, user_a, user_b)
        else:
            info = dict(roomId=rid, reveal=coach_row[0], icebreaker=coach_row[1], dateIdea=coach_row[2])
        msg_count = self.db.one("SELECT count(*) FROM match_messages WHERE room_id=?", rid)[0]
        return dict(
            **info,
            peer=user_b if user_a == self.uid else user_a,
            score=score,
            state=state,
            messageCount=msg_count,
        )

    def submit_feedback(self, room_id, sentiment, reason=None):
        rid, user_a, user_b, _, _ = self._verify_room(room_id)
        clean_sentiment = norm(sentiment).replace(" ", "_")
        if clean_sentiment not in ("great", "okay", "not_clicking", "no_spark"):
            raise ValueError("Sentiment must be great, okay, or not_clicking")
        clean_reason = str(reason or "").strip() or None
        with self.db.transaction(self.uid):
            self.db.run(
                """INSERT INTO match_feedback(uid,room_id,sentiment,reason,updated_at)
                   VALUES(?,?,?,?,?) ON CONFLICT(uid,room_id)
                   DO UPDATE SET sentiment=excluded.sentiment,reason=excluded.reason,updated_at=excluded.updated_at""",
                self.uid, rid, clean_sentiment, clean_reason, now(),
            )
            if clean_sentiment in ("not_clicking", "no_spark"):
                self.db.run("UPDATE match_rooms SET state='closed' WHERE room_id=?", rid)
                note = f"Match {rid} feedback: {clean_sentiment}" + (f" ({clean_reason})" if clean_reason else "")
                self.db.run(
                    "INSERT INTO memories VALUES(?,?,?,?)",
                    self.uid, uuid.uuid4().hex, note, now(),
                )
                refresh(self.db, self.uid, self.service)
                self._matcher.shortlist(self.uid)
        return dict(roomId=rid, sentiment=clean_sentiment, reason=clean_reason,
                    roomClosed=clean_sentiment in ("not_clicking", "no_spark"))

    def turn(self, room_id, text):
        if filler(text):
            return ""
        info = self.summary(room_id)
        cmd = command(text)
        if cmd in ("leave", "start talking", "exit", "bye"):
            self._warmup_step.pop(room_id, None)
            self._awaiting_reason.discard(room_id)
            return "Stepping out now—enjoy talking privately!"
        if room_id in self._awaiting_reason:
            self._awaiting_reason.discard(room_id)
            self.submit_feedback(room_id, "not_clicking", reason=text.strip())
            return "Got it. I've closed this room, saved your feedback to improve future matches, and checked for your next match."
        if cmd in ("open conversation", "reveal", "start", "resume"):
            return f"{info['reveal']} {info['icebreaker']} Say warm up for a quick 3-question icebreaker, date idea for a meetup suggestion, or check in to share feedback."
        if cmd in ("warm up", "warmup", "icebreaker"):
            self._warmup_step[room_id] = 0
            return WARMUP_QUESTIONS[0]
        if room_id in self._warmup_step:
            step = self._warmup_step[room_id] + 1
            if step < len(WARMUP_QUESTIONS):
                self._warmup_step[room_id] = step
                return "Love that! " + WARMUP_QUESTIONS[step]
            self._warmup_step.pop(room_id, None)
            return f"Warm-up complete! {info['dateIdea']} Say start talking whenever you're ready to chat privately."
        if cmd in ("date idea", "suggest a date", "date", "meetup"):
            return info["dateIdea"]
        if cmd in ("check in", "checkin", "feedback"):
            return "How is the vibe going with your match so far: great, okay, or not clicking?"
        if any(phrase in cmd for phrase in ("not clicking", "no spark", "didn't click", "didnt click", "mismatch")):
            self._awaiting_reason.add(room_id)
            return "Thanks for being honest. What felt off—communication, lifestyle pace, distance, or just no spark?"
        if cmd in ("great", "going great", "good", "awesome", "okay", "ok", "fine"):
            sentiment = "great" if cmd in ("great", "going great", "good", "awesome") else "okay"
            self.submit_feedback(room_id, sentiment)
            return f"Glad to hear it! {info['dateIdea']}"
        return f"{info['icebreaker']} You can also say warm up, date idea, check in, or start talking."
