
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class ConversationState:

    language: str = "en-IN"

    user_turns: int = 0

    assistant_turns: int = 0

    history: list[dict] = field(
        default_factory=list
    )

    started_at: str = field(
        default_factory=lambda:
        datetime.now(timezone.utc).isoformat()
    )

    def add_user_message(self, text: str):

        text = text.strip()

        if not text:
            return

        self.user_turns += 1

        self.history.append({
            "role": "user",
            "text": text,
        })

    def add_assistant_message(self, text: str):

        text = text.strip()

        if not text:
            return

        self.assistant_turns += 1

        self.history.append({
            "role": "assistant",
            "text": text,
        })

    def set_language(self, language: str):

        self.language = language

    def get_statistics(self) -> dict:

        return {
            "language": self.language,
            "user_turns": self.user_turns,
            "assistant_turns": self.assistant_turns,
            "total_messages": len(self.history),
            "started_at": self.started_at,
        }
