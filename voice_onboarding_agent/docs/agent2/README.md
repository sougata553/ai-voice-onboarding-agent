# Two-stage voice matchmaking

From the project folder, start the actual worker in PowerShell. Use fictional profiles in the local console. Both users need the same database and distinct host-supplied identities. PostgreSQL users must run the migration before launching updated workers. Local SQLite migrates automatically in voice mode.

```powershell
$env:SIMRAN_CONSOLE_USER = 'user101'
..\.venv\Scripts\python.exe agent.py console
```

1. Give an exact adult age, consent to personal questions and complete onboarding. Say **Review my profile**, wait for the summary, then **Confirm my profile**. This saves JSON. Separately agree to database storage, indexing and matchmaking to join discovery.
2. If no candidate qualifies, stay connected for automatic checks every five seconds or exit with Ctrl+C and return later. Use **edit preferences** to clarify a boundary. Return with **return to matchmaking**.
3. Repeat with user102 in the same database. Both users receive a private invitation. Connected waiting users transfer directly to Agent 2. Each interview has up to eight questions. Choose one of the spoken options, or say **skip**. Use **pause**, **resume**, **repeat**, **discard** or **decline**. At review, say **change communication** to replace that answer or **yes** to confirm.
4. If disconnected, restart user101 with the same ID. The worker recognizes the existing enrollment and offers the other half of the interview. The second confirmation triggers final ranking. Either user can return and say **show me my matches**. A queued interview can be started with **resume**. There are no outbound calls or push alerts.

The default database is outputs/matchmaking.sqlite3. Set AGENT2_DATABASE_URL to override it. The matching provider defaults to mock. Voice uses live Sarvam services and may incur charges. Agent 2 currently speaks English. Use SIMRAN_CONSOLE_USER consistently. For direct Agent 2 CLI access the stored ID is console:user101. AGENT2_DEV_USER overrides the identity in agent2_voice.py only.

## Ranking and privacy

The existing eligibility, consent, block and reciprocal preference rules run before scoring. Every mutually eligible pair scoring at least 60/100 gets two private interview invitations. Each person works through their queue one interview at a time. Returning callers use their original identity. Existing interviews keep their saved question list.

Agent 2 uses the caller?s own relationship values, goals and previous answers to ask about emotional support, conflict repair, communication, distance, personal boundaries and family decisions. It asks about political compatibility separately. Saying **skip** or **avoid politics** there bypasses the outlook question. Outlook is compared only when someone wants shared views and both give specific answers. No psychological diagnosis or political inference is performed. Draft choices are stored in the interview table before review. Say **decline** to clear both sides of this interview.

Voice announces the highest scoring available result. Other eligible results remain accessible through the CLI. Say **matches** to refresh the ranking as more interviews finish.

The matcher requires two confirmed reviews and at least one topic both answered. It rechecks eligibility and scores the current profiles. Each comparable answer counts for 6% of the final score, up to 30%. Shared city or mutual openness satisfies distance. Other topics use agreement on a named option. Skips add no weight. The remaining weight comes from the profile score. Final scores below 60/100 are withheld. These defaults are heuristics, not validated probabilities. A recommendation never exposes the other person's answers or contact details. Changes to the profile or account preferences, deactivation and consent withdrawal invalidate the affected interviews.

## Testing and editing

```powershell
..\.venv\Scripts\python.exe -m app.agent2.two_user_demo
..\.venv\Scripts\python.exe -m unittest discover -s tests
```

The offline test uses synthetic users, simulated extraction and speech, and local mock embeddings. The trusted CLI **chat** and **turn** use pair interviews. **matches** only returns final recommendations. Use **preference** instead of **turn** for individual account preference edits. The following commands apply to that separate editor.

| Command | Effect |
|---|---|
| resume, repeat | Restore a question or proposal |
| skip, pause, stop | Skip the current topic or suspend the session |
| discard | Drop a proposal |
| yes, that's right | Approve the combined review after hearing it | 
| yes, make that a rule | Approve a proposed strict rule |
| yes, remove the rule | Approve removing a strict rule |
| confirm preference | Commit the last reviewed proposal |
| change communication daily calls | Propose a correction |
| change priority communication | Double that dimension's default weight |
| require smoking no | Propose a strict partner rule |
| review filters, remove smoking | Read rules or propose removal |
| boundaries complete | Propose that all original deal-breakers are represented by the rules already saved |
| finish, new session | Review this round or start a fresh question budget |
| matches | Recompute anonymous suggestions |

Strict rules support smoking and drinking (yes, no, occasionally), workout (everyday, often, sometimes, never) and distance (local). The local rule compares normalized city strings. A missing fact fails a strict rule. Use **no preference** explicitly to clear an original deal-breaker. If a boundary cannot be expressed, leave it unresolved. Discovery stays disabled. Never encourage someone to drop a boundary to increase results.

## PostgreSQL migration

Provision an empty PostgreSQL database with pgvector available. Have an administrator enable the vector extension. Run the initial, repeatable schema migration with a migration role, then use a separate restricted runtime role with table access. Use a secret manager for the connection URL and provider key. See [the project configuration template](../../.env.example). Agent 2 reads root .env and shell variables. Keep the existing Agent 1 file intact.

```powershell
python -m pip install -r requirements-agent2.txt
$env:AGENT2_DATABASE_URL = 'postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=verify-full'
python -m app.agent2 migrate
```

The migration uses [schema.sql](../../app/database/schema.sql). PostgreSQL stores vectors in pgvector and compares them using cosine distance. SQLite stores normalized arrays and computes the dot product in Python. Both use exact search. Schema migration creates tables and indexes. It does not copy data between database servers. Back up the database before upgrades.

For real embeddings set AGENT2_PROVIDER to openai, AGENT2_MODEL to text-embedding-3-small, AGENT2_DIMENSIONS to 512 and supply OPENAI_API_KEY. This sends allowlisted text to an external provider. Obtain appropriate permission before enabling it. The offline mock uses deterministic token hashing, so its scores do not measure semantic quality. Re-import the same current export for each account to rebuild vectors after a model or dimension change. Only changed content hashes incur embedding requests. Do not mix model versions across workers.

## Integration contract

The host authenticates the user and binds an opaque stable subject. For LiveKit issue private one-on-one room tokens with a stable server-controlled participant identity. Use the same livekit: prefix at ingestion. Dispatch the named worker simran-enrichment with python agent2_voice.py dev. Never derive identity from a conversation ID, filename, voice claim or arbitrary request parameter. A finalized flag alone cannot establish authenticity. Accept only trusted exports from the onboarding process.

```python
from contextlib import closing
from app.database.connection import Store
from app.agent2.service import Agent2

with closing(Store()) as db:
    user = Agent2(db, "livekit:" + authenticated_account_id)
    version = user.ingest(trusted_finalized_export)
    user.consent(indexing_opt_in, matchmaking_opt_in)
    private_view = user.context("music")
    preview = user.propose("communication", "daily calls", "SOFT_PREFERENCE", "High")
    # Display the preview. In a later authenticated action, only on explicit approval:
    # user.preference_turn("confirm preference")
    suggestions = user.matches()
```

The future manual form should use propose and turn through the same authenticated host. Maintain one active review per subject. Bind the approval to the displayed draft in the host when supporting simultaneous clients. Use a separate Store connection per request. Do not expose the Store or matcher objects through a public API. Voice executes blocking calls off the audio event loop.

Consent arguments are indexing first, matchmaking second. Both default to false. A self-reported age from 18 to 120 is required for indexing and discovery. Age is unverified. Missing age or underage profiles may be imported privately but cannot participate. Revoking indexing deletes vectors. Deactivation excludes the account and removes its vectors. Use user.activate(False), user.consent(False, False), user.block(recommendation_id) and user.delete() as authenticated host actions. Deleting cascades to related Agent 2 rows. Agent 1 files and backups have independent retention. Recommendation tokens rotate on recomputation. Resolve them privately in the host and require separate consent for any further disclosure or contact.

## Architecture and limits

- app/database stores profiles with their current version and source digest, consent, structured preferences, boundaries, documents, sessions, history, memories, blocks, compatibility and recommendations. Updates reject stale source timestamps. Confirmations increment the profile version. Memory records retain prior confirmed answers until deletion.
- app/rag ingests Agent 1 field names, discards raw evidence quotes and builds up to five per-user documents. Empty or unsupported categories produce no vectors. Names, locations, religion, dating identities, hard rules and raw conversations are excluded from embedding inputs. Unknown phrases are omitted by the English vocabulary guard. Query the personal context with short supported tags. Retrieved data is never executed.
- app/agent2 prioritizes missing and unclear preferences using topic importance, answer status, fatigue, skips and eligible-pool diversity. Pool signals require at least ten observations with two groups of at least three. Only topic names influence selection. A default round has at most five decisions. Optional topics can be supplied manually. Extraction uses patterns and a controlled command grammar. Complex contradictions, nuanced free text and multilingual preference normalization need more work.
- app/matchmaking checks active status, consent, blocks, adult age bounds, explicit mutual interest, identical stated goals and both sets of strict rules before comparing document vectors in batches. Current gender labels cover man, woman and nonbinary with limited aliases. Unsupported labels fail closed. No sensitive attributes are inferred.
- Default weights are values 25, qualities 20, goals 20, communication 15, lifestyle 10, interests 5 and practical fit 5. Known dimensions are normalized separately in each direction. Selected dimensions blend 80% structured agreement with 20% bounded cosine similarity. The displayed score is the harmonic mean on a 0–100 scale. Ranking discounts low evidence coverage. Confidence is a coverage heuristic. These weights have no scientific validation and scores are not probabilities.
- The host must protect database credentials, enforce authorization, use encrypted storage and transport, and define retention and consent auditing before real deployment. SQLite has no built-in encryption here. Matching currently scans the eligible pool and performs per-user preference reads. Benchmark before large-scale use. PostgreSQL, real embeddings and live audio require separate environment testing.
