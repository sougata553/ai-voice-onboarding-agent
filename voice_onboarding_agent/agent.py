
import asyncio
import logging
import os
import re
import sys

from dotenv import load_dotenv

from livekit.agents import (
    Agent,
    AgentServer,
    room_io,
    AgentSession,
    JobContext,
    cli,
    llm,
)

from livekit.agents.llm import StopResponse
from livekit.plugins import sarvam, silero

from app.prompts import build_onboarding_prompt

from app.conversation_manager import (
    ConversationState,
)

from app.language_manager import (
    detect_language,
    get_language_name,
)

from app.profile_extractor import ProfileExtractor
from app.onboarding import Onboarding, SKIP
from app.localized_prompts import message, spoken_prompt
from app.progress import Progress
from app.profile_manager import FIELD_LABELS, ProfileManager


load_dotenv()

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(
    "voice-onboarding"
)


REVIEW_COMMANDS = {
    "review my profile",
    "summarize my profile",
    "show my profile",
    "finish onboarding",
    "review profile",
}

CONFIRM_COMMANDS = {
    "confirm my profile",
    "confirm profile",
}


def format_updates(updates):
    parts = []
    for field, value in updates:
        label = FIELD_LABELS.get(field, field).lower()
        display = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        parts.append(f"your {label} to {display}")
    return f"Okay, updated {', '.join(parts)}. " if parts else ""


def normalize_command(text: str) -> str:

    text = text.lower().strip()

    text = re.sub(
        r"[^\w\s]",
        "",
        text,
    )

    return " ".join(text.split())


def onboarding_instructions(
    language: str,
) -> str:

    return build_onboarding_prompt(language) + """

PROFILE REVIEW PROCESS

When the onboarding questions are completed,
ask the user to say Review my profile.

The application handles structured extraction,
review and final confirmation separately.

Do not generate JSON in a spoken response.

Do not claim that a profile has been exported.

Do not accept a general yes as final approval.

The user must explicitly say Confirm my profile
after the application reads the extracted profile.

If the user corrects information after a review,
accept the correction and ask them to say
Review my profile again.

Final profile review commands are in English.
"""


class OnboardingAgent(Agent):

    def __init__(self, progress=None) -> None:
        self.progress = progress

        self.state = ConversationState()

        self.extractor = ProfileExtractor()

        self.profile_manager = ProfileManager()
        self.flow = Onboarding()
        self.turn_lock = asyncio.Lock()

        self.review_handle = None

        self.voice_tts = sarvam.TTS(
            target_language_code="en-IN",
            model=os.getenv(
                "SARVAM_TTS_MODEL",
                "bulbul:v4-flash",
            ),
            speaker="simran_en_customer",
            pace=1.0,
        )

        super().__init__(

            instructions=onboarding_instructions(
                "English"
            ),

            stt=sarvam.STT(
                language="unknown",
                model=os.getenv(
                    "SARVAM_STT_MODEL",
                    "saaras:v4",
                ),
                mode="transcribe",
            ),

            llm=sarvam.LLM(
                model=os.getenv(
                    "SARVAM_LLM_MODEL",
                    "sarvam-105b-conversations",
                ),
            ),

            tts=self.voice_tts,
        )

    async def on_enter(self):

        logger.info(
            "Starting onboarding conversation"
        )

        if getattr(self, "progress", None):
            saved = await asyncio.to_thread(self.progress.load)
            if saved:
                self.flow, language, review = saved
                self.resumed = True
                await self.change_language(language, llm.ChatContext())
                prompt = message("review", language) if review else spoken_prompt(self.flow, language)
                self.session.say(message("welcome", language) + " " + prompt, allow_interruptions=True)
                return

        self.session.say(
            "Hello, I am Simran, your onboarding agent. You can skip any questions. May I know your name?",
            allow_interruptions=True,
        )

    async def change_language(
        self,
        new_language: str,
        turn_ctx: llm.ChatContext,
    ):

        if new_language == self.state.language:
            return

        language_name = get_language_name(
            new_language
        )

        self.voice_tts.update_options(
            target_language_code=new_language
        )

        self.state.set_language(new_language)

        await self.update_instructions(
            onboarding_instructions(
                language_name
            )
        )

        turn_ctx.add_message(
            role="system",
            content=(
                f"Respond in {language_name}. "
                "Continue the current conversation "
                "without restarting."
            ),
        )

        logger.info(
            "Language changed to %s",
            language_name,
        )

    async def review_profile(self):

        self.profile_manager.invalidate_review()
        self.review_handle = None
        try:
            self.profile_manager.set_draft(self.flow.draft)
            summary = self.profile_manager.build_summary()

            self.review_handle = self.session.say(
                summary,
                allow_interruptions=False,
                add_to_chat_ctx=False,
            )

        except Exception as error:

            self.profile_manager.invalidate_review()

            logger.error(
                "Profile review failed: %s",
                type(error).__name__,
            )

            self.session.say(
                "I could not prepare your profile "
                "right now. Please say review my "
                "profile again to retry."
            )

    async def confirm_profile(self):

        manager = self.profile_manager

        if manager.finalized:

            self.session.say(
                "Your profile has already "
                "been finalized."
            )

            return

        handle = self.review_handle

        # Confirmation is allowed only after
        # the actual recap finishes successfully.
        if (
            not manager.pending_confirmation
            or handle is None
            or not handle.done()
            or handle.interrupted
            or handle.exception() is not None
        ):

            manager.invalidate_review()

            self.session.say(
                "Please review your complete profile "
                "before confirming. Say review "
                "my profile to begin."
            )

            return

        try:

            path = await asyncio.to_thread(manager.confirm_and_export)

            logger.info(
                "Profile exported: %s",
                path,
            )

            self.session.say(
                "Thank you for confirming. "
                "Your onboarding is complete. "
                "Your profile has been exported "
                "successfully as a local JSON file."
            )

        except Exception as error:

            logger.error(
                "Profile export failed: %s",
                type(error).__name__,
            )

            self.session.say(
                "I could not export your profile. "
                "Please try confirming again."
            )

    async def on_user_turn_completed(
        self,
        turn_ctx: llm.ChatContext,
        new_message: llm.ChatMessage,
    ) -> None:

        async with self.turn_lock:
            try:
                await self.process_turn(turn_ctx, new_message)
            finally:
                if self.progress and getattr(self, "stage", "onboarding") == "onboarding":
                    try:
                        if self.profile_manager.finalized or self.flow.stopped:
                            await asyncio.to_thread(self.progress.clear)
                        elif self.state.user_turns or getattr(self, 'resumed', False):
                            await asyncio.to_thread(
                                self.progress.save, self.flow, self.state.language,
                                self.profile_manager.pending_confirmation,
                            )
                    except Exception:
                        logger.exception("Could not update onboarding checkpoint")

    async def process_turn(self, turn_ctx, new_message):
        text = (
            new_message.text_content or ""
        ).strip()

        if not text:
            raise StopResponse()

        command = normalize_command(text)

        manager = self.profile_manager

        # Prevent modifications after finalization.
        if manager.finalized:

            self.session.say(
                "Your onboarding is already complete. "
                "Please start a new session if you "
                "want to create another profile."
            )

            raise StopResponse()

        if self.flow.stopped:
            self.session.say(spoken_prompt(self.flow, self.state.language))
            raise StopResponse()

        # Explicit review command.
        if command in REVIEW_COMMANDS:

            await self.change_language(
                "en-IN",
                turn_ctx,
            )

            await self.review_profile()

            raise StopResponse()

        # Explicit confirmation command.
        if command in CONFIRM_COMMANDS:

            await self.change_language(
                "en-IN",
                turn_ctx,
            )

            await self.confirm_profile()

            raise StopResponse()

        reviewed = manager.pending_confirmation
        manager.invalidate_review()
        self.review_handle = None
        self.state.add_user_message(text)
        language = detect_language(text, self.state.language)
        await self.change_language(language, turn_ctx)

        word = text.lower().strip(" .!?।,")
        if word in {"pause", "pause onboarding", "pause for now", "अभी रुकिए", "थोड़ी देर रुकिए",
                    "একটু থামুন", "আপাতত বিরতি", "পজ"}:
            self.paused = True
            self.session.say(message("pause", language))
            raise StopResponse()
        if word in {"resume", "continue", "फिर से शुरू करें", "आगे बढ़ें", "আবার শুরু করুন", "চালিয়ে যান"}:
            self.paused = False
            self.session.say(message("welcome", language) + " " + spoken_prompt(self.flow, language))
            raise StopResponse()
        if getattr(self, "paused", False) and word not in {"stop", "cancel", "stop onboarding", "रुकिए", "থামুন"}:
            self.session.say(message("pause", language))
            raise StopResponse()

        rephrase = command in {"rephrase", "please rephrase", "what do you mean", "repeat"}
        self.flow.last_updates = []
        if not rephrase and not self.flow.handle_control(text):
            history = [self.flow.context(), {"role": "user", "text": text}]
            try:
                delta = await asyncio.to_thread(self.extractor.extract, history)
                self.flow.apply(delta)
            except Exception as error:
                logger.error("Answer extraction failed: %s", type(error).__name__)
                self.session.say(message("retry", language))
                raise StopResponse()

        prompt = spoken_prompt(self.flow, language)
        if reviewed and not self.flow.stopped and not rephrase:
            prompt = message("review", language)
        updates = getattr(self.flow, "last_updates", None)
        if updates and not self.flow.stopped and not rephrase:
            prompt = format_updates(updates) + prompt
        if not rephrase:
            self.session.say(prompt, allow_interruptions=True)
            raise StopResponse()

        turn_ctx.add_message(
            role="system",
            content=f"Translate or naturally rephrase ONLY this next line in "
                    f"{get_language_name(language)}: {prompt}",
        )

    async def on_exit(self):

        logger.info(
            "Session statistics: %s",
            self.state.get_statistics(),
        )

        logger.info(
            "Profile finalized: %s",
            self.profile_manager.finalized,
        )


class MatchmakingAgent(OnboardingAgent):
    """Bind the confirmed export to the host identity, never to a spoken name."""
    subject = None
    watcher = None
    prompts = {
        "matching": "May I store and index this profile for matchmaking with other people "
                    "and continue in English? Say yes or no.",
    }

    async def on_enter(self):
        self.stage = "closed"
        if self.subject:
            from app.agent2.voice_transfer import enrolled
            if await asyncio.to_thread(enrolled, self.subject):
                await self.check_queue()
                return
        self.stage = "onboarding"
        await super().on_enter()

    async def check_queue(self):
        from app.agent2.voice_transfer import ready
        from app.matchmaking.interviews import WAIT
        from agent2_voice import EnrichmentVoice
        stage = self.stage
        available = await asyncio.to_thread(ready, self.subject)
        if self.stage != stage:
            return
        if available:
            self.stage = "closed"
            self.session.update_agent(EnrichmentVoice(self.subject))
        else:
            self.stage = "waiting"
            self.session.say(WAIT + " To clarify any deal-breakers, say edit preferences.")

            if self.watcher is None:
                from app.agent2.voice_transfer import watch_invitations
                self.watcher = asyncio.create_task(watch_invitations(self.subject, self.notify))

    async def notify(self):
        if self.stage == "waiting":
            await self.check_queue()

    async def on_exit(self):
        if self.watcher:
            self.watcher.cancel()
        await super().on_exit()

    def ask(self, stage):
        self.stage = stage
        self.prompt_handle = self.session.say(self.prompts[stage], allow_interruptions=False)

    def stop_interview(self, line):
        if self.watcher:
            self.watcher.cancel()
        self.stage = "closed"
        self.session.say(line)

    async def process_turn(self, turn_ctx, new_message):
        from app.agent2.conversation import command
        word = command(new_message.text_content or "")
        if self.stage == "closed":
            raise StopResponse()
        if self.stage == "waiting":
            if word == "edit preferences":
                from agent2_voice import EnrichmentVoice
                self.stage = "closed"
                self.session.update_agent(EnrichmentVoice(self.subject, editing=True))
            elif word in ("stop", "pause", "cancel"):
                self.stop_interview("You can return later to check for matches.")
            else:
                await self.check_queue()
            raise StopResponse()
        if self.stage == "onboarding":
            try:
                return await super().process_turn(turn_ctx, new_message)
            finally:
                if self.flow.stopped:
                    self.stage = "closed"
        handle = self.prompt_handle
        if word in ("no", "stop", "cancel", "no thanks"):
            self.stop_interview("I've stopped. I won't transfer this profile.")
        elif not handle.done() or handle.interrupted or handle.exception() is not None:
            self.ask(self.stage)
        elif word not in ("yes", "yes please", "i agree"):
            self.ask(self.stage)
        elif self.stage == "matching":
            from app.agent2.voice_transfer import import_confirmed
            try:
                self.subject = await asyncio.to_thread(import_confirmed, self.profile_manager, self.subject)
                await self.check_queue()
            except Exception:
                logger.exception("Matchmaking handoff failed")
                self.session.say("I couldn't finish the transfer. Your local export is saved.")
                self.ask("matching")
        raise StopResponse()

    async def confirm_profile(self):
        await super().confirm_profile()
        if self.profile_manager.finalized:
            if getattr(self, "progress", None):
                await asyncio.to_thread(self.progress.clear)
            from app.agent2.voice_transfer import import_confirmed
            try:
                self.subject = await asyncio.to_thread(import_confirmed, self.profile_manager, self.subject)
            except Exception:
                logger.exception("Profile database save failed")
                self.stop_interview("Your local profile is exported, but I couldn't save it to the database.")
                return
            age = self.flow.draft["profile"]["age"]
            if type(age) is int and 18 <= age <= 120:
                self.stop_interview(
                    "Your profile is saved. When a preliminary match is ready, you'll be invited to a separate Agent 2 interview."
                )
            else:
                self.stop_interview("Your profile is saved. A self-reported adult age is required for matchmaking.")


class VoiceDemoAgent(MatchmakingAgent):
    """One fresh synthetic caller per demo run."""


server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext):

    logger.info(
        "Starting voice onboarding session"
    )

    options = room_io.RoomOptions()
    if "console" in sys.argv[1:] or cli.AgentsConsole.get_instance().enabled:
        identity = "console:" + os.getenv("SIMRAN_CONSOLE_USER", "local")
    else:
        participant = await ctx.wait_for_participant()
        options = room_io.RoomOptions(participant_identity=participant.identity)
        identity = "livekit:" + participant.identity

    if identity.startswith("console:") and os.getenv("SIMRAN_VOICE_DEMO") == "1":
        agent = VoiceDemoAgent()
    else:
        if identity == "console:local" and not os.getenv("SIMRAN_CONSOLE_USER"):
            from uuid import uuid4
            identity = "console:" + uuid4().hex
            logger.info("Return with SIMRAN_CONSOLE_USER=%s", identity.split(":")[1])
        agent = MatchmakingAgent(Progress(identity))
        agent.subject = identity

    session = AgentSession(
        vad=silero.VAD.load(
            min_speech_duration=0.1,
            min_silence_duration=0.5,
        ),

        turn_handling={
            "turn_detection": "stt",

            "endpointing": {
                "min_delay": 0.5,
            },

            "interruption": {
                "enabled": True,
                "mode": "vad",
                "min_duration": 0.25,
                "min_words": 0,
                "false_interruption_timeout": 2.0,
                "resume_false_interruption": True,
            },
        },
    )

    @session.on("conversation_item_added")
    def on_conversation_item_added(event):

        item = event.item

        if item.role == "assistant":

            text = item.text_content or ""

            if text.strip():

                agent.state.add_assistant_message(
                    text
                )

                logger.info(
                    "Assistant turn completed: %s",
                    agent.state.assistant_turns,
                )

    @session.on("agent_state_changed")
    def on_agent_state_changed(event):

        logger.info(
            "Agent state: %s -> %s",
            event.old_state,
            event.new_state,
        )

    @session.on("error")
    def on_session_error(event):

        logger.error(
            "Voice pipeline error. "
            "Recoverable: %s. Error type: %s",
            event.error.recoverable,
            type(event.error).__name__,
        )

    await session.start(
        room=ctx.room,
        room_options=options,
        agent=agent,
    )


if __name__ == "__main__":
    cli.run_app(server)
