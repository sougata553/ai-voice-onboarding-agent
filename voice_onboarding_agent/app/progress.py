"""Short-lived local checkpoints. Never persist permission to export."""
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from app.onboarding import Onboarding

DATABASE = Path(__file__).resolve().parents[1] / ".progress" / "drafts.sqlite3"
TTL = 24 * 60 * 60


class Progress:
    def __init__(self, identity, path=DATABASE):
        if not identity:
            raise ValueError("Missing resume identity")
        self.key = hashlib.sha256(identity.encode()).hexdigest()
        self.path = path

    def _connect(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS drafts "
                   "(user_key TEXT PRIMARY KEY, expires REAL, payload TEXT)")
        return db

    def load(self):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM drafts WHERE expires <= ?", (time.time(),))
            row = db.execute("SELECT payload FROM drafts WHERE user_key=?", (self.key,)).fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        flow = Onboarding()
        flow.draft = data["draft"]
        flow.status = {int(i): status for i, status in data["status"].items()}
        flow.finished = data["finished"]
        return flow, data["language"], data["review"]

    def save(self, flow, language, review=False):
        payload = json.dumps(dict(draft=flow.draft, status=flow.status,
                                  finished=flow.finished, language=language, review=review))
        with closing(self._connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO drafts VALUES (?, ?, ?)",
                       (self.key, time.time() + TTL, payload))

    def clear(self):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM drafts WHERE user_key=?", (self.key,))
