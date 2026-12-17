import json
from app.rag.documents import tags


def personal(db, uid, service, query=None):
    row = db.one("""SELECT data,version,state,pending,draft,turns,indexing,matching,eligible,active
        FROM profiles JOIN sessions USING(uid) JOIN consent USING(uid) WHERE uid=?""", uid)
    if not row:
        raise LookupError("No profile")
    data, version, state, pending, draft, turns, indexing, matching, adult, active = row
    docs = list(db.run("SELECT kind,content,metadata FROM documents WHERE uid=?", uid))
    if query and docs:
        text = " ".join(sorted(tags(query)))
        if text:
            vector = service.batch([text])[text]
            scores = similarities(db, uid, service, vector)
            docs.sort(key=lambda d: scores.get(d[0], -1), reverse=True)
    saved = json.loads(draft) if draft else {}
    # Legacy sessions stored one proposal directly.
    single = saved if "preferenceKey" in saved else saved.get("single")
    return dict(**json.loads(data), version=version, state=state, pending=pending,
                draft=single, answers=saved.get("answers", {}),
                reviewing=saved.get("reviewing", False), turns=turns,
                indexing=bool(indexing), matching=bool(matching), active=bool(active),
                adultSelfReported=bool(adult), preferences=db.prefs(uid),
                history=dict(db.run("SELECT topic,outcome FROM history WHERE uid=?", uid)),
                memories=[r[0] for r in db.run(
                    "SELECT summary FROM memories WHERE uid=? ORDER BY updated DESC LIMIT 30", uid)],
                documents=[dict(content=c, **json.loads(m)) for _, c, m in docs])


def similarities(db, uid, service, vector):
    if db.pg:
        return dict(db.run("""SELECT kind,1-(embedding <=> CAST(? AS vector)) FROM documents
            WHERE uid=? AND metadata::jsonb->>'embeddingVersion'=?""",
                           json.dumps(vector), uid, service.version))
    return {k: sum(a*b for a, b in zip(vector, json.loads(v)))
            for k, v, m in db.run("SELECT kind,embedding,metadata FROM documents WHERE uid=?", uid)
            if json.loads(m)["embeddingVersion"] == service.version}


def candidate_scores(db, uid, keys, service):
    """Compare documents only for a batch that passed both users' rules."""
    if not keys:
        return {}
    result = {key: {} for key in keys}
    marks = ",".join("?" for _ in keys)
    if db.pg:
        expression = "1 - (a.embedding <=> b.embedding)"
        version = "a.metadata::jsonb->>'embeddingVersion'=? AND b.metadata::jsonb->>'embeddingVersion'=?"
    else:
        expression = "a.embedding,b.embedding"
        version = """json_extract(a.metadata,'$.embeddingVersion')=?
                     AND json_extract(b.metadata,'$.embeddingVersion')=?"""
    sql = f"""SELECT b.uid,a.kind,b.kind,{expression} FROM documents a JOIN documents b
              ON (a.kind=b.kind OR (a.kind='partner' AND b.kind='identity')
                  OR (a.kind='identity' AND b.kind='partner'))
              WHERE a.uid=? AND b.uid IN ({marks}) AND {version}"""
    for key, left, right, *values in db.run(sql, uid, *keys, service.version, service.version):
        if left == right == "partner":
            continue
        score = values[0] if db.pg else sum(
            x*y for x, y in zip(json.loads(values[0]), json.loads(values[1])))
        label = "reversePartner" if right == "partner" else left
        result[key][label] = min(1, max(0, score))
    return result
