"""Trusted host binds an authenticated subject. Never derive it from spoken text."""
import json
import re
import uuid

from app.agent2.conversation import YES, NO, LABELS, command, explain, filler, greeting, interpret, preview, strict
from app.agent2.preferences import extract, proposal
from app.agent2.questions import AdaptiveQuestionEngine, TOPICS
from app.database.connection import now
from app.matchmaking.engine import MatchmakingEngine
from app.rag.documents import refresh
from app.rag.embedding_service import EmbeddingService
from app.rag.profile_ingestion import ingest
from app.rag.retrieval import personal


class Agent2:
    def __init__(self, db, subject, embeddings=None, questions=None, weights=None):
        if not re.fullmatch(r"[a-zA-Z0-9:_-]{1,128}", subject):
            raise ValueError("Stable opaque account ID required")
        self.db, self.uid = db, subject
        self.service = embeddings or EmbeddingService()
        self.questions = questions or AdaptiveQuestionEngine()
        self._matcher = MatchmakingEngine(db, self.service, weights)

    def context(self, query=None):
        return personal(self.db, self.uid, self.service, query)

    def ingest(self, export):
        with self.db.transaction(self.uid):
            version = ingest(self.db, self.uid, export)
            refresh(self.db, self.uid, self.service)
            return version

    def consent(self, indexing, matching):
        if type(indexing) is not bool or type(matching) is not bool or matching and not indexing:
            raise ValueError("Explicit indexing and matching choices required")
        with self.db.transaction(self.uid):
            current = self.context()
            if indexing and not current["adultSelfReported"]:
                raise ValueError("Requires a self-reported adult age")
            if (current["indexing"], current["matching"]) == (indexing, matching):
                refresh(self.db, self.uid, self.service)
                if matching:
                    self._matcher.shortlist(self.uid)
                return
            self.db.run("UPDATE consent SET indexing=?,matching=?,updated=? WHERE uid=?",
                        int(indexing), int(matching), now(), self.uid)
            self.db.invalidate(self.uid)
            refresh(self.db, self.uid, self.service)
            if matching:
                self._matcher.shortlist(self.uid)

    def activate(self, active):
        if type(active) is not bool:
            raise ValueError("Invalid status")
        with self.db.transaction(self.uid):
            self.db.run("UPDATE profiles SET active=? WHERE uid=?", int(active), self.uid)
            self.db.invalidate(self.uid)
            refresh(self.db, self.uid, self.service)

            if active:
                self._matcher.shortlist(self.uid)

    def delete(self):
        with self.db.transaction(self.uid):
            self.db.run("DELETE FROM profiles WHERE uid=?", self.uid)

    def block(self, recommendation_id):
        with self.db.transaction(self.uid):
            row = self.db.one("SELECT other FROM recommendations WHERE uid=? AND token=?",
                              self.uid, recommendation_id)
            if not row:
                raise ValueError("Unknown recommendation")
            self.db.run("INSERT INTO blocks VALUES(?,?) ON CONFLICT DO NOTHING", self.uid, row[0])
            self.db.run("DELETE FROM interviews WHERE (uid=? AND other=?) OR (uid=? AND other=?)",
                        self.uid, row[0], row[0], self.uid)
            for table in ("recommendations", "compatibility"):
                self.db.run(f"DELETE FROM {table} WHERE (uid=? AND other=?) OR (uid=? AND other=?)",
                            self.uid, row[0], row[0], self.uid)
            user_a, user_b = sorted((self.uid, row[0]))
            self.db.run("DELETE FROM match_rooms WHERE user_a=? AND user_b=?", user_a, user_b)

    def matches(self, limit=5):
        with self.db.transaction(self.uid):
            return self._matcher.recommend(self.uid, limit)

    def rooms(self):
        rows = self.db.run(
            """SELECT r.room_id,r.user_a,r.user_b,r.score,r.state,r.created_at,
                      i.reveal,i.icebreaker,i.date_idea
               FROM match_rooms r LEFT JOIN match_icebreakers i USING(room_id)
               WHERE (r.user_a=? OR r.user_b=?) AND r.state='active' ORDER BY r.created_at DESC""",
            self.uid, self.uid,
        )
        return [
            dict(
                roomId=room_id,
                peer=user_b if user_a == self.uid else user_a,
                score=score,
                state=state,
                createdAt=created_at,
                reveal=reveal,
                icebreaker=icebreaker,
                dateIdea=date_idea,
            )
            for room_id, user_a, user_b, score, state, created_at, reveal, icebreaker, date_idea in rows
        ]

    def send_chat(self, room_id, body):
        text = str(body or "").strip()
        if not text:
            raise ValueError("Message body is required")
        with self.db.transaction(self.uid):
            room = self.db.one(
                "SELECT 1 FROM match_rooms WHERE room_id=? AND state='active' AND (user_a=? OR user_b=?)",
                room_id, self.uid, self.uid,
            )
            if not room:
                raise LookupError("Match room not found")
            msg = dict(id=uuid.uuid4().hex, roomId=room_id, sender=self.uid, body=text, createdAt=now())
            self.db.run(
                "INSERT INTO match_messages(id,room_id,sender,body,created_at) VALUES(?,?,?,?,?)",
                msg["id"], room_id, self.uid, text, msg["createdAt"],
            )
            return msg

    def chat_history(self, room_id):
        room = self.db.one(
            "SELECT 1 FROM match_rooms WHERE room_id=? AND (user_a=? OR user_b=?)",
            room_id, self.uid, self.uid,
        )
        if not room:
            raise LookupError("Match room not found")
        rows = self.db.run(
            "SELECT id,room_id,sender,body,created_at FROM match_messages WHERE room_id=? ORDER BY created_at, id",
            room_id,
        )
        return [
            dict(id=mid, roomId=rid, sender=sender, body=body, createdAt=created_at)
            for mid, rid, sender, body, created_at in rows
        ]

    def _session(self, state, topic=None, draft=None, increment=0, answers=None, reviewing=False):
        if answers is None:
            raw = self.db.one("SELECT draft FROM sessions WHERE uid=?", self.uid)[0]
            answers = json.loads(raw).get("answers", {}) if raw else {}
        draft = dict(single=draft, answers=answers, reviewing=reviewing) if draft or answers else None
        self.db.run("UPDATE sessions SET state=?,pending=?,draft=?,turns=turns+? WHERE uid=?",
                    state, topic, json.dumps(draft) if draft else None, increment, self.uid)

    def _history(self, key, question, outcome):
        self.db.run("""INSERT INTO history VALUES(?,?,?,?,?) ON CONFLICT(uid,topic)
            DO UPDATE SET outcome=excluded.outcome,updated=excluded.updated,question=excluded.question""",
                    self.uid, key, question, outcome, now())

    def _review(self, c):
        if not c["answers"]:
            return "There aren't any new answers to review."
        self._session("READY_FOR_REVIEW", c["pending"], answers=c["answers"], reviewing=True)
        summary = ". ".join(
            f"{LABELS.get(k, k).capitalize()}: {item['preferredValue'] or 'no preference'}"
            for k, item in c["answers"].items())
        return f"Here's what I heard. {summary}. Shall I save these preferences together?"

    def _answer(self, c, item):
        key = item["preferenceKey"]
        if c["draft"] or strict(item, c["preferences"].get(key)) or key == "dealBreakers":
            return self._stage(c, item)
        answers = c["answers"]
        first = key not in answers
        answers.pop(key, None)
        answers[key] = item
        pending = c["pending"] if c["pending"] != key else None
        if not pending:
            self.db.run("DELETE FROM history WHERE uid=? AND topic=? AND outcome='pending'", self.uid, key)
        self._session("IN_PROGRESS", pending, increment=int(first), answers=answers)
        if c["reviewing"]:
            return self._review(self.context())
        prefix = ("Thanks. ", "Got it. ", "That helps. ", "")[c["turns"] % 4]
        return prefix + self._next()

    def _commit_answers(self, c):
        for item in c["answers"].values():
            if strict(item, c["preferences"].get(item["preferenceKey"])):
                raise ValueError("Please review this rule separately")
            self._write(c, item)
        self._refresh()
        self.db.run("DELETE FROM history WHERE uid=? AND outcome='pending'", self.uid)
        self._session("COMPLETED", answers={})
        return "I've saved your preferences. You can ask for matches whenever you're ready."

    def _stage(self, c, item):
        key = item["preferenceKey"]
        previous = c["preferences"].get(key)
        item["baseVersion"] = c["version"]
        item["individualReview"] = True
        self._session("READY_FOR_REVIEW", c["pending"], item)
        return preview(item, previous)

    def propose(self, key, value, kind="SOFT_PREFERENCE", importance="Medium"):
        with self.db.transaction(self.uid):
            c = self.context()
            if not c["adultSelfReported"]:
                raise ValueError("Adult profile required")
            return self._stage(c, proposal(key, value, kind, importance))

    def _confirm(self, c):
        item = c["draft"]
        item.pop("individualReview", None)
        if item.pop("baseVersion") != c["version"]:
            self._session("IN_PROGRESS", c["pending"])
            return "Your profile changed. Please review the question again."
        key = item["preferenceKey"]
        self._write(c, item)
        self._refresh()
        c["answers"].pop(key, None)
        pending = c["pending"] if c["pending"] != key else None
        self._session("IN_PROGRESS", pending, increment=1, answers=c["answers"])
        if pending == "dealBreakers" and item["preferenceType"] == "HARD_FILTER":
            return "Rule saved. Are there more rules, or is that your only boundary?"
        return "Got it. " + self._next()

    def _write(self, c, item):
        db, uid = self.db, self.uid
        key = item["preferenceKey"]
        item.update(confirmed=True, updatedAt=now())
        db.run("""INSERT INTO preferences VALUES(?,?,?) ON CONFLICT(uid,topic)
               DO UPDATE SET data=excluded.data""", uid, key, json.dumps(item))
        db.run("DELETE FROM boundaries WHERE uid=? AND topic=?", uid, key)
        if item["preferenceType"] == "HARD_FILTER":
            db.run("INSERT INTO boundaries VALUES(?,?,?)", uid, key, item["preferredValue"])
        action = "Corrected" if key in c["preferences"] else "Confirmed"
        db.run("INSERT INTO memories VALUES(?,?,?,?)", uid, uuid.uuid4().hex,
               f"{action} {key}: {item['preferredValue']}", now())
        self._history(key, TOPICS[key][1], "confirmed")
    
    def _refresh(self):
        db, uid = self.db, self.uid
        db.run("UPDATE profiles SET version=version+1,updated=? WHERE uid=?", now(), uid)
        db.invalidate(uid)
        refresh(db, uid, self.service)

    def _next(self):
        c = self.context()
        if c["state"] == "COMPLETED" and c["turns"] != 0:
            return "Session complete. Say new session for more questions or ask for matches."
        # Drafts inform only this conversation, never candidate ranking.
        c["preferences"].update(c["answers"])
        diversity = self._matcher.diversity(self.uid) if not c["pending"] else ()
        key = self.questions.choose(c, diversity)
        if not key:
            if c["answers"]:
                return self._review(c)
            self._session("COMPLETED")
            return "That's enough for now. You can ask for matches or change a preference."
        question = self.questions.render(key, c)
        self._history(key, question, "pending")
        self._session("IN_PROGRESS", key)
        return question

    def turn(self, text, interpreter=None):
        from app.matchmaking.interviews import interview
        with self.db.transaction(self.uid):
            return interview(self, text)

    def preference_turn(self, text, interpreter=None):
        """Separate account-level preference and strict rule editor."""
        text = text.strip()
        if filler(text):
            return ""
        cmd = command(text)
        is_greeting = greeting(text)
        prepared = snapshot = None
        if (interpreter and not is_greeting and len(cmd.split()) >= 4 and cmd not in YES | NO
                and not cmd.startswith(("change ", "require ", "remove ", "prefer "))
                and cmd not in ("yes make that a rule", "yes remove the rule", "i don't know")):
            before = self.context()
            target = (before["draft"] or {}).get("preferenceKey") or before["pending"]
            if (target and before["active"] and before["adultSelfReported"]
                    and before["state"] != "PAUSED" and not before["reviewing"] and not interpret(target, text)
                    and target != "dealBreakers"):
                snapshot = (before["version"], before["pending"], before["draft"])
                prepared = interpreter(target, text)
        with self.db.transaction(self.uid):
            c = self.context()
            if not c["adultSelfReported"] or not c["active"]:
                return "An active self-reported adult profile is required."
            key, draft = c["pending"], c["draft"]
            # Older sessions could store a reaction as evidence or as the parsed answer.
            if draft and any(
                filler(value) or greeting(value)
                for value in (draft["evidence"], draft["preferredValue"]) if value is not None
            ):
                self._session("IN_PROGRESS", key)
                if not is_greeting and cmd != "open conversation":
                    return self._next()
                draft = None
            if (cmd in ("open conversation", "resume", "start") and draft
                    and not draft.get("individualReview") and draft["baseVersion"] == c["version"]
                    and draft["preferenceKey"] != "dealBreakers"
                    and not strict(draft, c["preferences"].get(draft["preferenceKey"]))):
                draft.pop("baseVersion")
                c["draft"] = None
                return self._answer(c, draft)
            if cmd == "matches" and c["state"] != "COMPLETED":
                if draft:
                    return preview(draft, c["preferences"].get(draft["preferenceKey"]))
                if c["reviewing"]:
                    return self._review(c)
                if key or c["answers"] or c["state"] == "PAUSED":
                    return "Before matching, you can answer, skip or say finish. " + self._next()
                cmd = "open conversation"
            if cmd == "open conversation":
                opener = self.questions.opening(c) if not draft and not c["answers"] else None
                if opener:
                    # Return the unanswered topic to the adaptive queue, without marking it skipped.
                    self.db.run("DELETE FROM history WHERE uid=? AND outcome='pending'", self.uid)
                    self._session("IN_PROGRESS", opener)
                    return self._next()
                cmd = "resume"
            if cmd in ("pause", "stop"):
                self._session("PAUSED", key, draft, reviewing=c["reviewing"])
                return "Paused. Say resume when ready."
            if c["reviewing"]:
                if cmd in ("resume", "repeat", "start", "review", "finish") or is_greeting:
                    return self._review(c)
                if c["state"] == "PAUSED":
                    return "Say resume to hear your review again."
                if cmd in YES | {"confirm preferences", "confirm preference"}:
                    return self._commit_answers(c)
                if cmd == "discard":
                    self.db.run("DELETE FROM history WHERE uid=? AND outcome='pending'", self.uid)
                    self._session("COMPLETED", answers={})
                    return "I've discarded the unconfirmed answers."
                if cmd in NO or cmd in ("okay", "ok", "maybe", "not sure"):
                    return "What would you like to change? You can also say discard."
                if not cmd.startswith(("change ", "require ", "prefer ", "remove ")) and not interpret(key, text):
                    return "Tell me what to change, for example, change communication to daily calls."
            if not draft and cmd in ("review", "review preferences") and not c["answers"]:
                return self._review(c)
            if not draft and cmd in ("review", "review preferences", "finish", "confirm preferences", "confirm preference") and c["answers"]:
                return self._review(c)
            if is_greeting:
                line = self._stage(c, draft) if draft else self._next()
                return "Hi, I'm here. " + line
            if cmd == "new session" and not draft and not c["answers"]:
                self.db.run("UPDATE sessions SET turns=0 WHERE uid=?", self.uid)
                return self._next()
            if cmd in ("resume", "start", "repeat"):
                if draft:
                    if draft["baseVersion"] != c["version"]:
                        self._session("IN_PROGRESS", key)
                        return self._next()
                    return self._stage(c, draft)
                return self._next()
            if c["state"] == "PAUSED":
                return "Say resume to continue."
            if cmd == "review filters":
                rules = self.db.run("SELECT topic,value FROM boundaries WHERE uid=?", self.uid)
                return ", ".join(f"{k}: {v}" for k,v in rules) or "No confirmed strict rules."
            if cmd == "matches":
                results = self._matcher.recommend(self.uid)
                return " ".join(r["explanation"] for r in results) or "No eligible recommendations right now."
            if draft:
                previous = c["preferences"].get(draft["preferenceKey"])
                if strict(draft, previous):
                    required = ("yes make that a rule" if draft["preferenceType"] == "HARD_FILTER"
                                else "yes remove the rule")
                    if cmd == required:
                        return self._confirm(c)
                    if cmd in YES:
                        return preview(draft, previous)
                elif cmd in YES:
                    return self._confirm(c)
                if cmd in NO:
                    self._session("IN_PROGRESS", key)
                    return "I won't save that. " + self._next()
                if cmd in ("okay", "ok", "maybe", "not sure"):
                    return "I haven't saved that yet. " + preview(draft, previous)
            if cmd == "confirm preference":
                return self._confirm(c) if draft else "There is no pending change."
            if cmd == "discard" and not draft and c["answers"]:
                self._session("COMPLETED", answers={})
                self.db.run("DELETE FROM history WHERE uid=? AND outcome='pending'", self.uid)
                return "I've discarded the unconfirmed answers."
            if cmd == "discard":
                self._session("IN_PROGRESS", key)
                return self._next()
            if cmd == "skip" and key:
                self._history(key, TOPICS[key][1], "skipped")
                self._session("IN_PROGRESS", increment=1)
                return self._next()
            if cmd == "finish":
                if c["answers"]:
                    return self._review(c)
                self.db.run("DELETE FROM history WHERE uid=? AND outcome='pending'", self.uid)
                self._session("COMPLETED")
                return "Session complete. Unconfirmed changes were discarded."
            if cmd == "boundaries complete" and key == "dealBreakers":
                if not self.db.one("SELECT 1 FROM boundaries WHERE uid=?", self.uid):
                    return "Specify a rule first, or say no preference to clear the original boundary."
                return self._stage(c, proposal(key, "all covered by confirmed rules"))
            if cmd in ("maybe", "not sure", "unsure", "i don't know", ""):
                return "What would work best for you? You can also skip."
            topic = draft["preferenceKey"] if draft else key
            if not draft and c["answers"] and cmd.startswith(("actually ", "i meant ", "no i meant ")):
                topic = next(reversed(c["answers"]))
                text = re.sub(r"^(?:actually|i meant|no,? i meant)[, ]+", "", text, flags=re.I)
            if not draft and cmd in ("okay", "ok"):
                return self._next()
            if cmd in YES | NO and topic not in ("smoking", "drinking"):
                return self._next()
            if cmd in ("what do you mean", "can you explain", "for example", "give me an example"):
                return explain(topic)
            if prepared:
                if snapshot != (c["version"], key, draft):
                    return "Your answers changed while we were talking. Could you repeat that?"
                if prepared == "explain":
                    return explain(topic)
                if prepared == "clarify":
                    return "I want to make sure I understand. " + explain(topic)
                return self._answer(c, prepared)
            if text.endswith("?") and not cmd.startswith(("change ", "require ", "remove ")):
                return "You can answer in your own words or skip this one. " + (
                    self._stage(c, draft) if draft else self._next())
            item = interpret(topic, text) if topic or c['reviewing'] else None
            if item:
                item["evidence"] = text
                return self._answer(c, item)
            if not topic and not cmd.startswith(("change ", "prefer ", "require ", "remove ")):
                return self._next()
            if not cmd.startswith(("change ", "require ", "prefer ", "remove ")) and (
                    " or " in cmd or "not sure" in cmd or "depends" in cmd):
                return "Which would you prefer, or should I record no preference?"
            if draft and cmd.startswith(("no ", "actually ", "i meant ", "sorry ")):
                text = re.sub(r"^(?:(?:no|actually|i meant|sorry)[, ]+)+", "", text, flags=re.I)
            if topic == "dealBreakers" and not cmd.startswith(("require ", "remove ", "change ")) and cmd not in ("none", "no preference"):
                return "I couldn't turn that into a rule safely. Could you give an example, like smoking is a deal-breaker?"
            return self._answer(c, extract(topic, text.rstrip(".")))
