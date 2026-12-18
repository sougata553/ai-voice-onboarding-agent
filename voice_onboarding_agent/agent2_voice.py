"""Separate LiveKit worker. Only dispatch this worker to private Agent 2 rooms."""
import asyncio
import os
import sys
from contextlib import closing

from dotenv import load_dotenv
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, cli, room_io
from livekit.agents.llm import StopResponse
from livekit.plugins import sarvam, silero

from app.agent2.conversation import YES, command
from app.agent2.natural import understand
from app.agent2.service import Agent2
from app.database.connection import Store

load_dotenv()
server = AgentServer()


def respond(subject, text, interpreter=None, editing=False):
    with closing(Store()) as db:
        try:
            user = Agent2(db, subject)
            if editing:
                return user.preference_turn(text, interpreter=interpreter)
            return user.turn(text)
        except LookupError:
            return "Please complete onboarding before starting this session."
        except ValueError:
            return "Please clarify that preference, or say skip."


class EnrichmentVoice(Agent):
    def __init__(self, subject, editing=False):
        self.subject = subject
        self.editing = editing
        self.lock = asyncio.Lock()
        self.last_speech = None
        self.watcher = None
        super().__init__(
            instructions="Speak only the supplied enrichment question.",
            stt=sarvam.STT(language="unknown", model=os.getenv("SARVAM_STT_MODEL", "saaras:v4"),
                           mode="transcribe"),
            llm=sarvam.LLM(model=os.getenv("SARVAM_LLM_MODEL", "sarvam-105b-conversations")),
            tts=sarvam.TTS(target_language_code="en-IN", speaker="simran_en_customer",
                           model=os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash"), pace=1.0))

    async def speak(self, text):
        async with self.lock:
            previous = self.last_speech
            if command(text) in YES | {"confirm preferences", "confirm preference", "yes make that a rule", "yes remove the rule"}:
                if (previous is None or not previous.done() or previous.interrupted
                        or previous.exception() is not None):
                    text = "repeat"
            try:
                if command(text) == "edit preferences":
                    self.editing = True
                    text = "resume"
                elif command(text) == "return to matchmaking":
                    self.editing = False
                    text = "open conversation"
                line = await asyncio.to_thread(respond, self.subject, text, understand,
                                               getattr(self, "editing", False))
            except Exception:
                line = "I couldn't complete that request. Please try again."
            if line:
                from app.matchmaking.interviews import PENDING, WAIT
                from app.agent2.voice_transfer import watch_invitations
                if self.watcher and self.watcher is not asyncio.current_task():
                    self.watcher.cancel()
                self.watcher = None
                if not self.editing and (line in (PENDING, WAIT) or line.startswith(
                        ("Both interviews", "Your best available", "I've closed", "No final"))):
                    self.watcher = asyncio.create_task(watch_invitations(self.subject, self.notify))
                self.last_speech = self.session.say(line, allow_interruptions=True)

    async def notify(self):
        await self.speak("resume")

    async def on_exit(self):
        if self.watcher:
            self.watcher.cancel()

    async def on_enter(self):
        if getattr(self, "editing", False):
            await self.speak("resume")
        else:
            await self.speak("open conversation")

    async def on_user_turn_completed(self, turn_ctx, new_message):
        if new_message.text_content:
            await self.speak(new_message.text_content)
        raise StopResponse()


@server.rtc_session(agent_name="simran-enrichment")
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
    session = AgentSession(
        vad=silero.VAD.load(min_speech_duration=0.1, min_silence_duration=0.5),
        turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.5},
                       "interruption": {"enabled": True, "mode": "vad", "min_duration": 0.25,
                                        "min_words": 0, "false_interruption_timeout": 2.0,
                                        "resume_false_interruption": True}})
    await session.start(room=ctx.room, room_options=options, agent=EnrichmentVoice(subject),
                        record=False)


if __name__ == "__main__":
    cli.run_app(server)
