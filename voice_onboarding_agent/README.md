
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
