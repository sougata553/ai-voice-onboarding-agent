
# Voice Agent Integration Guide

## 1. Overview

The voice agent is a standalone Python
application responsible for conversational
onboarding and structured profile extraction.

The existing matchmaking application is
responsible for authentication, application
UI, database operations and user management.

## 2. Existing Application Stack

- Flutter frontend
- Node.js 20
- Express 4
- MongoDB and Mongoose
- JWT authentication

## 3. Agent Responsibilities

- Receive audio through LiveKit
- Recognize user speech
- Generate conversational responses
- Convert AI responses into audio
- Maintain session-specific context
- Extract structured profile information
- Validate extracted values
- Request explicit user confirmation
- Export confirmed JSON

## 4. Integration Developer Responsibilities

- Authenticate users through the application
- Generate secure LiveKit access tokens
- Create or assign voice session rooms
- Connect Flutter audio to LiveKit
- Associate sessions with authenticated users
- Receive finalized profile data
- Validate data against the production schema
- Persist approved fields into MongoDB
- Provide profile review UI
- Handle production security and privacy

## 5. Proposed Integration Flow

1. User signs in through the Flutter app.

2. Node.js authenticates the user.

3. Backend creates or assigns a LiveKit room
   and returns an authorized access token.

4. Flutter connects to the LiveKit room.

5. The Python agent joins the assigned room.

6. The user completes voice onboarding.

7. The agent extracts and validates profile
   information.

8. The user reviews and confirms the profile.

9. The integration developer implements
   a secure mechanism to transfer finalized
   profile data to the Node.js backend.

10. The backend validates and updates the
    authenticated user's profile in MongoDB.

Steps involving Flutter, Node.js, identity
mapping and result transfer are proposed
integration work and are not implemented
by this standalone agent.

## 6. Output Contract

The agent exports a JSON object containing:

status:
    draft or finalized

profile:
    Structured matchmaking profile fields

evidence:
    Original user quotations supporting
    extracted profile values

skipped_fields:
    Fields explicitly declined by the user

needs_review:
    Unresolved or invalid profile values

session_id:
    Unique agent session identifier

confirmed_at:
    UTC confirmation timestamp

## 7. Missing Information

Unanswered fields remain null.

The backend must not automatically overwrite
existing user information with null values
without an explicit product decision.

## 8. Profile Schema

The integration developer must compare the
prototype profile schema with the actual
production Mongoose schema before saving.

The standalone agent does not populate
every field in the production application.

Sensitive attributes must not be inferred.

## 9. Data Transfer

Current implementation:

Confirmed data is written to a local
JSON file on the machine running the agent.

Future integration options:

- Authenticated backend API
- Secure internal event transport
- Authorized result retrieval service

The integration team must implement and
secure the selected mechanism.

## 10. Security Requirements

- Keep LiveKit API secrets server-side.
- Keep Sarvam API keys server-side.
- Never expose credentials in Flutter.
- Never trust a session ID as authentication.
- Validate all incoming profile data.
- Prevent cross-user session data leakage.
- Define transcript retention policies.
- Encrypt and restrict production storage.
- Obtain appropriate user consent.

## 11. Handover Boundary

The standalone Python developer delivers
the voice agent, extraction logic, validation,
JSON output and technical documentation.

Production application integration is
outside the standalone agent scope.

