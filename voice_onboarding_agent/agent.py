
import asyncio
import logging
import os
import re

from dotenv import load_dotenv

from livekit.agents import (
    Agent,
    AgentServer,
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
from app.profile_manager import ProfileManager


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

    def __init__(self) -> None:

        self.state = ConversationState()

        self.extractor = ProfileExtractor()

        self.profile_manager = ProfileManager()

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

        self.session.say(
            "Hello! I am Simran, your onboarding "
            "assistant. I would love to get to know "
            "you better. You can skip any question. "
            "May I know your name?",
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

        logger.info(
            "Starting structured profile extraction"
        )

        self.profile_manager.invalidate_review()

        self.review_handle = None

        # Take a snapshot of conversation history.
        history = [
            dict(item)
            for item in self.state.history
        ]

        try:

            # Run the blocking API request in a
            # separate thread to avoid blocking
            # the voice agent's event loop.
            draft = await asyncio.to_thread(
                self.extractor.extract,
                history,
            )

            self.profile_manager.set_draft(
                draft
            )

            summary = (
                self.profile_manager.build_summary()
            )

            logger.info(
                "Profile extraction completed"
            )

            # Read actual validated profile values.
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

    def confirm_profile(self):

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

            path = manager.confirm_and_export()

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

            self.confirm_profile()

            raise StopResponse()

        # Any new conversation input invalidates
        # an earlier profile review.
        if manager.pending_confirmation:

            manager.invalidate_review()

            self.review_handle = None

            turn_ctx.add_message(
                role="system",
                content=(
                    "The previous profile review "
                    "is no longer valid. Accept the "
                    "user's latest information and "
                    "ask them to say Review my "
                    "profile again before confirming."
                ),
            )

        # Store normal onboarding conversation.
        self.state.add_user_message(text)

        new_language = detect_language(
            text,
            self.state.language,
        )

        await self.change_language(
            new_language,
            turn_ctx,
        )

        logger.info(
            "User turn completed: %s",
            self.state.user_turns,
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


server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext):

    logger.info(
        "Starting voice onboarding session"
    )

    agent = OnboardingAgent()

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
        agent=agent,
    )


if __name__ == "__main__":
    cli.run_app(server)
