"""Separate LiveKit worker for Agent 3 (Post-Match Connection & Date Coach)."""
import asyncio
import os
import sys
from contextlib import closing

from dotenv import load_dotenv
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, cli, room_io
from livekit.agents.llm import StopResponse
from livekit.plugins import sarvam, silero

from app.agent3.coach import Agent3
from app.database.connection import Store

load_dotenv()
server = AgentServer()


def coach_reply(subject, room_id, text):
    with closing(Store()) as db:
        try:
            coach = Agent3(db, subject)
            return coach.turn(room_id, text)
        except LookupError:
            return "This match room is not active yet."
        except ValueError:
            return "Please share whether it's going great, okay, or not clicking."


class ConnectionCoachVoice(Agent):
    def __init__(self, subject, room_id=None):
        self.subject = subject
        self.room_id = room_id
        self.lock = asyncio.Lock()
        super().__init__(
            instructions="Speak only the supplied post-match coaching response.",
            stt=sarvam.STT(language="unknown", model=os.getenv("SARVAM_STT_MODEL", "saaras:v4"),
                           mode="transcribe"),
            llm=sarvam.LLM(model=os.getenv("SARVAM_LLM_MODEL", "sarvam-105b-conversations")),
            tts=sarvam.TTS(target_language_code="en-IN", speaker="simran_en_customer",
                           model=os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash"), pace=1.0),
        )

    def _resolve_room(self):
        if self.room_id:
            return self.room_id
        with closing(Store()) as db:
            row = db.one(
                "SELECT room_id FROM match_rooms WHERE (user_a=? OR user_b=?) AND state='active' ORDER BY created_at DESC LIMIT 1",
                self.subject, self.subject,
            )
            self.room_id = row[0] if row else None
            return self.room_id

    async def speak(self, text):
        async with self.lock:
            room_id = await asyncio.to_thread(self._resolve_room)
            if not room_id:
                self.session.say("You don't have an active match room yet.", allow_interruptions=True)
                return
            line = await asyncio.to_thread(coach_reply, self.subject, room_id, text)
            if line:
                self.session.say(line, allow_interruptions=True)

    async def on_enter(self):
        await self.speak("open conversation")

    async def on_user_turn_completed(self, turn_ctx, new_message):
        if new_message.text_content:
            await self.speak(new_message.text_content)
        raise StopResponse()


@server.rtc_session(agent_name="simran-coach")
async def entrypoint(ctx: JobContext):
    options = room_io.RoomOptions()
    if "console" in sys.argv[1:] or cli.AgentsConsole.get_instance().enabled:
        subject = os.getenv("AGENT2_DEV_USER") or "console:" + os.environ["SIMRAN_CONSOLE_USER"]
    else:
        participant = await ctx.wait_for_participant()
        subject = "livekit:" + participant.identity
        options = room_io.RoomOptions(participant_identity=participant.identity)

    def prepare():
        with closing(Store()) as db:
            if not db.pg:
                db.migrate()

    await asyncio.to_thread(prepare)
    room_id = os.getenv("SIMRAN_MATCH_ROOM") or None
    session = AgentSession(
        vad=silero.VAD.load(min_speech_duration=0.1, min_silence_duration=0.5),
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"min_delay": 0.5},
            "interruption": {
                "enabled": True, "mode": "vad", "min_duration": 0.25,
                "min_words": 0, "false_interruption_timeout": 2.0,
                "resume_false_interruption": True,
            },
        },
    )
    await session.start(
        room=ctx.room, room_options=options,
        agent=ConnectionCoachVoice(subject, room_id=room_id), record=False,
    )


if __name__ == "__main__":
    cli.run_app(server)
