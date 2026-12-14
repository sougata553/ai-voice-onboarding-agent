
# AI Voice Onboarding Agent — Test Report

## 1. Project Overview

Standalone AI Voice Onboarding Agent for a
matchmaking platform using Python, LiveKit
and Sarvam AI.

## 2. Testing Environment

- Operating System: Windows
- Python Version: 3.14.7
- LiveKit Agents: 1.9.0
- STT: Sarvam Saaras V4
- LLM: Sarvam 105B Conversations
- TTS: Sarvam Bulbul V4 Flash
- Voice Activity Detection: Silero VAD

## 3. Functional Testing

| Test Case | Status |
|---|---|
| LiveKit Cloud connection | Passed |
| Local voice conversation | Passed |
| Speech-to-text | Passed |
| LLM response generation | Passed |
| Text-to-speech | Passed |
| Conversation memory | Passed |
| Real-time interruptions | Pending verification |
| Hindi conversation | Pending verification |
| Bengali conversation | Pending verification |
| Language switching | Pending verification |
| User corrections | Pending verification |
| Skipped questions | Pending verification |
| Profile extraction | Pending verification |
| JSON validation | Pending verification |
| Profile confirmation | Pending verification |
| JSON export | Pending verification |
| Session isolation | Pending verification |
| API retry handling | Pending verification |

## 4. Automated Testing

- Phase 2: 13 planned unit tests
- Phase 3: 17 planned unit tests
- Phase 4: 11 planned unit tests
- Additional profile schema tests

Actual tests passed: To be updated
Actual tests failed: To be updated

Testing command:

    python -m unittest discover -s tests -v

## 5. Performance

Initial measured results across three turns:

| Metric | Average |
|---|---|
| End-to-end latency | 1.40 seconds |
| LLM first-token latency | 401 ms |
| TTS first-byte latency | 405 ms |
| Turn detection | 507 ms |

## 6. Security and Privacy

- API credentials stored in environment variables.
- Generated profile files excluded from Git.
- Session-specific conversation state.
- Explicit confirmation required for JSON export.
- Sensitive information must not be inferred.
- Production database integration is excluded.

## 7. Known Limitations

- Profile confirmation commands use English.
- Language detection is based on scripts
  and predefined language-switching phrases.
- AI-generated extraction requires user review.
- Local JSON files are not encrypted.
- Production integration is not implemented.

## 8. Project Scope

The standalone Python agent is responsible for
voice onboarding, profile extraction, validation
and JSON export.

Flutter, Node.js, MongoDB and authentication
integration are the responsibilities of the
application integration developer.

## 9. Final Status

Development implementation prepared.

Final acceptance status is subject to successful
automated and end-to-end testing.
