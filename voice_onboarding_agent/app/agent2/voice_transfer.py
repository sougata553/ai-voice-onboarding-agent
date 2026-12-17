"""Identity-bound spoken opt-in and transfer to the matchmaking worker."""
import json
from contextlib import closing

from app.agent2.service import Agent2
from app.database.connection import Store


def enrolled(subject):
    with closing(Store()) as db:
        if not db.pg:
            db.migrate()
        return bool(db.one("""SELECT 1 FROM profiles JOIN consent USING(uid)
                            WHERE uid=? AND eligible=1 AND active=1 AND matching=1 AND indexing=1""",
                           subject))


def import_confirmed(manager, subject=None):
    if not manager.finalized:
        raise ValueError("Confirm the profile first")
    data = json.loads(manager.output_path.read_text(encoding="utf8"))
    if data != manager.draft:
        raise ValueError("Expected this caller's confirmed profile")
    subject = subject or "demo:" + manager.session_id
    age = data["profile"].get("age")
    with closing(Store()) as db:
        if not db.pg:
            db.migrate()
        user = Agent2(db, subject)
        user.ingest(data)
        if type(age) is int and 18 <= age <= 120:
            user.consent(True, True)
    return subject


def ready(subject):
    """Check the private queue without starting or consuming an interview."""
    with closing(Store()) as db, db.transaction(subject):
        user = Agent2(db, subject)
        user._matcher.shortlist(subject)
        return bool(db.one("SELECT 1 FROM interviews WHERE uid=? AND state<>'declined'", subject))
