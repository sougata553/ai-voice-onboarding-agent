import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, url=None):
        url = url or os.getenv("AGENT2_DATABASE_URL")
        if not url:
            folder = Path(__file__).resolve().parents[2] / "outputs"
            folder.mkdir(exist_ok=True)
            url = str(folder / "matchmaking.sqlite3")
        self.pg = url.startswith(("postgres://", "postgresql://"))
        if self.pg:
            import psycopg
            self.db = psycopg.connect(url, autocommit=True)
        else:
            self.db = sqlite3.connect(url, isolation_level=None)
            self.db.execute("PRAGMA foreign_keys=ON")

    def close(self):
        self.db.close()

    def migrate(self):
        schema = Path(__file__).with_name("schema.sql").read_text()
        if self.pg:
            self.run("CREATE EXTENSION IF NOT EXISTS vector")
        else:
            schema = schema.replace(" VECTOR ", " TEXT ")
        for sql in schema.split(";"):
            if sql.strip():
                self.run(sql)

    def run(self, sql, *args):
        return self.db.execute(sql.replace("?", "%s") if self.pg else sql, args)

    def one(self, sql, *args):
        return self.run(sql, *args).fetchone()

    @contextmanager
    def transaction(self, uid):
        self.run("BEGIN" if self.pg else "BEGIN IMMEDIATE")
        try:
            if self.pg:
                self.run("SELECT pg_advisory_xact_lock(hashtextextended(?,0))", uid)
            yield
            self.run("COMMIT")
        except BaseException:
            self.run("ROLLBACK")
            raise

    def invalidate(self, uid):
        for table in ("recommendations", "compatibility", "interviews"):
            self.run(f"DELETE FROM {table} WHERE uid=? OR other=?", uid, uid)
        self.run("DELETE FROM match_rooms WHERE user_a=? OR user_b=?", uid, uid)

    def prefs(self, uid):
        return {k: json.loads(v) for k, v in self.run(
            "SELECT topic,data FROM preferences WHERE uid=?", uid)}

    def matching_prefs(self, uid):
        # Private evidence and unrelated manual answers never enter candidate ranking.
        fields = ("preferredValue", "preferenceType", "importance")
        projection = ",".join(f"data::jsonb->>'{key}'" if self.pg else
                              f"json_extract(data,'$.{key}')" for key in fields)
        rows = self.run(f"""SELECT topic,{projection} FROM preferences WHERE uid=?
            AND topic IN ('firstDate','dateConversation','partnerQualities','relationshipValues','communication','distance',
            'support','space','affection','routine','travelStyle','sharedActivities','priority',
            'workout','drinking','smoking','partnerLifestylePreferences','dealBreakers')""", uid)
        return {topic: dict(zip(fields, values)) for topic, *values in rows}

