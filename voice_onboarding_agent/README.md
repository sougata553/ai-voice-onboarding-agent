## Two-stage matchmaking

Use [the two-user voice walkthrough](docs/agent2/README.md) for the current workflow. Run agent.py console with a different SIMRAN_CONSOLE_USER for each caller. After export and a separate opt-in, the worker stores the profile and checks for preliminary matches. Returning users resume with the same ID. Final recommendations require both users to confirm their private interviews.


# AI Voice Onboarding Agent

A standalone conversational AI voice agent
designed for a matchmaking platform.

The agent collects user profile information
through natural voice conversations and
exports structured, validated JSON after
explicit user confirmation.

## Technology Stack

- Python
- LiveKit Cloud
- LiveKit Agents Python SDK
- Sarvam Saaras V4 (Speech-to-Text)
- Sarvam 105B Conversations (LLM)
- Sarvam Bulbul V4 Flash (Text-to-Speech)
- Silero VAD (Voice Activity Detection)
- JSON
- Python unittest

## Features

- Real-time voice conversations
- Natural matchmaking onboarding
- Context-aware follow-up questions
- User correction handling
- Optional and skipped questions
- Voice interruption handling
- English, Hindi and Bengali support
- Structured profile extraction
- Schema-based validation
- Evidence tracking
- Spoken profile review
- Explicit user confirmation
- Session-specific JSON export
- Temporary extraction API retries
- Automated unit tests

Features must be verified against the
accompanying test report.

## Architecture

User Audio
    |
LiveKit
    |
Sarvam STT
    |
Conversation Manager
    |
Sarvam LLM
    |
Sarvam TTS
    |
User Audio Response

Profile review follows a separate pipeline:

Conversation History
    |
Profile Extractor
    |
Profile Validator
    |
Profile Manager
    |
User Review and Confirmation
    |
Final JSON Export

## Installation

1. Clone or download the repository.

2. Open the project directory.

3. Create a Python virtual environment.

    python -m venv .venv

4. Activate the virtual environment.

Windows PowerShell:

    .\.venv\Scripts\Activate.ps1

Linux or macOS:

    source .venv/bin/activate

5. Install dependencies.

    python -m pip install -r requirements.txt

6. Copy .env.example to .env.

Windows:

    Copy-Item .env.example .env

7. Configure LiveKit and Sarvam credentials.

Ensure the Sarvam account has sufficient
API credits.

## Running Locally

    python agent.py console

This command tests the voice agent using
the local microphone and speakers.

The installed SDK may report a legacy
console-mode deprecation warning.

## Running with LiveKit Cloud

    python agent.py dev

Open the LiveKit Cloud project dashboard
and start a test session using the console.

## Profile Review

During onboarding, the user can say:

    Review my profile

The application extracts structured data,
validates it and reads the resulting profile.

The user may correct information and
request another review.

## Profile Confirmation

After listening to the complete recap,
the user must explicitly say:

    Confirm my profile

An unrelated response such as Yes does
not finalize the profile.

## JSON Output

Confirmed profiles are exported into:

    outputs/profile_<session_id>.json

Each file contains:

- Profile status
- Structured profile fields
- Supporting user quotations
- Skipped fields
- Fields requiring review
- Unique session ID
- Confirmation timestamp

## Testing

Run all automated tests:

    python -m unittest discover -s tests -v

Run the independent extraction API test:

    python test_extraction.py

The extraction API test consumes Sarvam
credits. Mocked unit tests do not.

## Privacy

- Never commit the .env file.
- Never commit generated user profiles.
- Use synthetic profiles during testing.
- Do not infer sensitive personal attributes.
- Allow users to skip onboarding questions.
- Local JSON files are not encrypted.
- Configure appropriate transcript and
  telemetry retention before production use.

## Project Scope

This is an independent Python voice agent.

It does not implement:

- Flutter frontend
- Node.js or Express backend
- MongoDB integration
- JWT authentication
- Production user account management

These responsibilities belong to the
application integration developer.

## Known Limitations

- Profile review and confirmation commands
  currently use English.
- Language detection uses switching phrases
  and basic script detection.
- LLM-generated extraction can be inaccurate.
- Evidence matching does not guarantee
  semantic correctness.
- Production-grade storage and authentication
  are outside this implementation.
- Real-time interruption performance depends
  on microphone, network and audio settings.

## Developer Handover

See:

- docs/INTEGRATION_GUIDE.md
- docs/TEST_REPORT.md
- docs/sample_profile.json

## Resume an interrupted conversation

Simran saves the current draft, evidence, question status and language after
each turn in `.progress/drafts.sqlite3`. Disconnecting or closing the console
preserves progress for 24 hours after the last saved turn. Expired rows are
removed on the next load. Saying "stop" or "cancel" discards the draft.
Successful export also clears it. After reconnecting, a previous review
cannot authorize export. Say "Review my profile" again before confirming.

For a console test, use the same local test identifier on both runs.

```powershell
$env:SIMRAN_CONSOLE_USER = "demo-one"
python agent.py console
```

Choose a language, answer several questions, wait for the next question,
then press Ctrl+C and run the same command again. Use a different identifier
for each tester. Without it, the worker assigns a fresh ID and logs it for later use.

For LiveKit, use private one-on-one rooms and issue the same unique,
authenticated participant identity for each returning account. Use one
active session per identity and the same persistent storage across restarts.
Random identities cannot resume. Reused identities can expose another
person's draft. The local SQLite file contains unencrypted personal data.
Restrict access to the service account and keep it off shared workstations.

