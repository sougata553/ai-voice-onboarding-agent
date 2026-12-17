import hashlib
import json
from datetime import datetime, timezone

from app.database.connection import now
from app.profile_schema import PROFILE_FIELDS, empty_profile
from app.validate_profile import validate_profile


def adapt(export):
    if not isinstance(export, dict) or export.get("status") != "finalized":
        raise ValueError("Finalized Agent 1 export required")
    if set(export) - (set(empty_profile()) | {"confirmed_at", "session_id", "age_source"}):
        raise ValueError("Unknown export data")
    if not isinstance(export.get("confirmed_at"), str):
        raise ValueError("Missing confirmation timestamp")
    stamp = datetime.fromisoformat(export.get("confirmed_at") or "")
    if not stamp.tzinfo or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid confirmation time")
    p = export.get("profile")
    if validate_profile(p) or not p:
        raise ValueError("Invalid profile")
    profile = {**empty_profile()["profile"], **p}
    skipped = export.get("skipped_fields", [])
    unclear = export.get("needs_review", [])
    for fields in (skipped, unclear):
        if not isinstance(fields, list) or any(
                k not in PROFILE_FIELDS or profile[k] is not None for k in fields):
            raise ValueError("Invalid unresolved fields")
    evidence = export.get("evidence", {})
    if not isinstance(evidence, dict) or any(
            k not in PROFILE_FIELDS or not isinstance(v, str) or not v.strip()
            for k, v in evidence.items()):
        raise ValueError("Invalid evidence")
    # Discard conversation quotes and session identifiers at the trust boundary.
    data = json.dumps(dict(profile=profile, skipped=skipped, unclear=unclear),
                      sort_keys=True, allow_nan=False)
    if len(data) > 64000 or any(x in data.lower() for x in
                                ("api_key", "api key", "bearer ", "password=", "sk-proj-")):
        raise ValueError("Unsafe payload")
    return data, stamp.astimezone(timezone.utc).isoformat(), int((p.get("age") or 0) >= 18)


def ingest(db, uid, export):
    data, stamp, adult = adapt(export)
    digest = hashlib.sha256(data.encode()).hexdigest()
    row = db.one("SELECT version,confirmed_at,digest,data FROM profiles WHERE uid=?", uid)
    if row and row[2] == digest:
        return row[0]
    if row and stamp <= row[1]:
        raise ValueError("Stale or conflicting export")
    version = row[0] + 1 if row else 1
    db.run("""INSERT INTO profiles(uid,version,confirmed_at,digest,data,eligible,updated)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET version=excluded.version,
        confirmed_at=excluded.confirmed_at,digest=excluded.digest,data=excluded.data,
        eligible=excluded.eligible,updated=excluded.updated""",
           uid, version, stamp, digest, data, adult, now())
    if not row:
        db.run("INSERT INTO sessions VALUES(?,'NOT_STARTED',NULL,NULL,0)", uid)
        db.run("INSERT INTO consent VALUES(?,0,0,?)", uid, now())
    else:
        old = json.loads(row[3])
        if old["profile"]["dealBreakers"] != json.loads(data)["profile"]["dealBreakers"]:
            for table in ("preferences", "history"):
                db.run(f"DELETE FROM {table} WHERE uid=? AND topic='dealBreakers'", uid)
        db.run("UPDATE sessions SET pending=NULL,draft=NULL,state='NOT_STARTED',turns=0 WHERE uid=?", uid)
        db.run("DELETE FROM history WHERE uid=? AND outcome='pending'", uid)
    if not adult and row:
        db.run("UPDATE consent SET indexing=0, matching=0, updated=? WHERE uid=?", now(), uid)
    db.invalidate(uid)
    return version
