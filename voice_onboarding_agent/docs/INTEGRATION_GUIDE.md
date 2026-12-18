# Voice Agent Mobile & Backend Integration Guide

## 1. Overview

This repository provides a standalone two-stage Python voice AI service built on **LiveKit Agents**, **Sarvam AI** (`saaras:v4` STT, `sarvam-105b-conversations` LLM, `bulbul:v4-flash` TTS), and **Silero VAD**:

- **Agent 1 (`agent.py`)**: Voice onboarding (23 structured questions in English, Hindi, or Bengali), spoken profile review, explicit `"Confirm my profile"`, JSON export, and database ingestion. Once confirmed, the Agent 1 session closes completely.
- **Agent 2 (`agent2_voice.py`, `agent_name="simran-enrichment"`)**: Separate, independent voice interview session for users who pass preliminary matchmaking (`score >= 60/100`). Asks personalized emotional, psychological, values, future, and optional political compatibility questions privately, then computes final compatibility and opens a shared match room.

Your mobile app (Flutter) and application backend (Node.js / Express + JWT) handle authentication, LiveKit token generation, push notifications, and chat/call UI.

---

## 2. Running the Python Voice Workers

1. **Install dependencies:**
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt -r requirements-agent2.txt
   ```
2. **Configure `.env` (copy from `.env.example`):**
   - `LIVEKIT_URL`
   - `LIVEKIT_API_KEY`
   - `LIVEKIT_API_SECRET`
   - `SARVAM_API_KEY`
   - `AGENT2_DATABASE_URL` (SQLite path by default at `outputs/matchmaking.sqlite3`, or PostgreSQL + `pgvector` URL)
   - Optional: `OPENAI_API_KEY` + `AGENT2_PROVIDER=openai` (defaults to `mock` hash embeddings if unset)
3. **Initialize database tables (for PostgreSQL or fresh SQLite):**
   ```bash
   python -m app.agent2 migrate
   ```
4. **Start both LiveKit workers:**
   ```bash
   python agent.py start
   python agent2_voice.py start
   ```

---

## 3. Identity Binding (Critical)

Both `agent.py` and `agent2_voice.py` bind the session to the authenticated LiveKit participant identity:
- `"livekit:" + participant.identity`
- Your backend **must** issue LiveKit access tokens with `participant.identity` set to the user's stable, authenticated account ID (e.g. `user_123`).
- Never derive user identity from spoken names.

---

## 4. End-to-End Mobile Integration Flow

### Stage 1: Onboarding (Agent 1)
1. User signs in on the Flutter app; backend authenticates via JWT.
2. Backend creates a LiveKit room and returns a LiveKit token with `identity = "<userId>"`.
3. Flutter connects to the LiveKit room; `agent.py` joins automatically.
4. Agent 1 asks the 23 questions, handles skips/corrections/language switches, reads `"Review my profile"`, and exports on `"Confirm my profile"`.
5. `MatchmakingAgent.confirm_profile()` saves the profile to the database (`profiles`, `consent`, `documents`), runs preliminary matchmaking (`shortlist`) for adults (`18–120`), and **closes the Agent 1 session**.

### Stage 2: Preliminary Match & Notification
1. Whenever a new user finishes onboarding (or via a background job), `MatchmakingEngine.shortlist(uid)` queues eligible pairs (`score >= 60/100`) into the `interviews` table (`state = 'queued'`).
2. Your backend checks whether a user has a queued or active interview via:
   - Python helper: `app.agent2.voice_transfer.ready("livekit:<userId>")`
   - Or SQL query: `SELECT 1 FROM interviews WHERE uid = 'livekit:<userId>' AND state NOT IN ('confirmed', 'declined')`
3. When a match is queued, your backend sends a push notification to both users inviting them to their Agent 2 interview.

### Stage 3: Personalized Pair Interview (Agent 2)
1. User taps the notification in Flutter.
2. Backend creates a private LiveKit room and dispatches the **`simran-enrichment`** agent (`agent2_voice.py`) with the user's LiveKit token (`identity = "<userId>"`).
3. Agent 2 announces *"A preliminary match is found!"* and asks the personalized psychological, emotional, values, future, and optional political questions.
4. User reviews their answers and says `"yes"` to confirm.
5. Once **both** users confirm, `MatchmakingEngine.recommend` calculates the final score (70% profile + up to 30% interview agreement). If `score >= 60/100`, it writes `recommendations` and creates an active row in `match_rooms`.

### Stage 4: Matched Users Start Talking
- **Rooms & Messaging API (`app.agent2.service.Agent2`):**
  - `agent.rooms()` → lists active match rooms (`roomId`, `peer`, `score`, `state`, `createdAt`).
  - `agent.send_chat(room_id, body)` → stores a message in `match_messages` (membership-checked).
  - `agent.chat_history(room_id)` → returns ordered messages (`id`, `roomId`, `sender`, `body`, `createdAt`).
- **Voice/Video Call:** You can also use `roomId` as the LiveKit room name to connect both matched users directly in Flutter.
- **CLI inspection:**
  ```bash
  python -m app.agent2 --user livekit:<userId> rooms
  python -m app.agent2 --user livekit:<userId> send <roomId> "Hello!"
  python -m app.agent2 --user livekit:<userId> messages <roomId>
  ```

---

## 5. Security Requirements

- Keep `LIVEKIT_API_SECRET`, `SARVAM_API_KEY`, and `OPENAI_API_KEY` strictly server-side; never embed them in Flutter.
- Always generate LiveKit tokens on your authenticated Node.js backend with a stable `participant.identity`.
- Never trust a spoken name or client-supplied session ID as authentication.
- `app/rag/profile_ingestion.py` strips raw evidence quotes and `session_id` before database storage, and `app/rag/documents.py` filters RAG embeddings through an English allowlist (`VOCAB`) excluding names, locations, religion, and raw prose.
