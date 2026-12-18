"""Offline two-user smoke test. Only synthetic answers and simulated speech."""
import asyncio
import json
from contextlib import closing
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from agent import OnboardingAgent, StopResponse
from app.agent2.service import Agent2
from app.conversation_manager import ConversationState
from app.database.connection import Store
from app.onboarding import Onboarding
from app.profile_extractor import ProfileExtractor
from app.profile_manager import ProfileManager
from app.question_bank import QUESTIONS
from app.rag.embedding_service import EmbeddingService


async def onboard(folder, second):
    manager = ProfileManager()
    manager.confirm_and_export = partial(manager.confirm_and_export, folder)
    bot = SimpleNamespace(flow=Onboarding(), profile_manager=manager, session=Mock(),
                          state=ConversationState(), extractor=Mock(), change_language=AsyncMock())
    bot.review_profile = OnboardingAgent.review_profile.__get__(bot)
    bot.confirm_profile = OnboardingAgent.confirm_profile.__get__(bot)
    handle = bot.session.say.return_value
    handle.done.return_value = True
    handle.interrupted = False
    handle.exception.return_value = None

    async def turn(text):
        try:
            await OnboardingAgent.process_turn(bot, Mock(), SimpleNamespace(text_content=text))
        except StopResponse:
            pass

    await OnboardingAgent.on_enter(bot)
    await turn("English")
    values = dict(location="Pune", education="Bachelors", lookingFor="Long-term Relationship",
                  preferredAgeMin=25, preferredAgeMax=32, relationshipValues="Trust",
                  drinking="Occasionally", smoking="No", workout="Often", dealBreakers="None",
                  partnerLifestylePreferences="Active weekends")
    if second:
        values.update(name="Tara", surname="Sen", age=27, gender="Woman", interestedIn="Men",
                      heightCm=165, profession="Designer", hobbies=["Music", "Reading"],
                      personalityType=["Creative"], partnerQualities="Curious",
                      introduction="I collect records.")
    else:
        values.update(name="Dev", surname="Rao", age=29, gender="Man", interestedIn="Women",
                      heightCm=178, profession="Teacher", hobbies=["Music", "Hiking"],
                      personalityType=["Curious"], partnerQualities="Creative",
                      introduction="I play guitar.")
    for q in QUESTIONS:
        assert bot.flow.current == q, bot.flow.status
        fields = {k: values[k] for k in q.fields if k in values}
        if not fields:
            await turn("skip")
            continue
        text = " ".join(", ".join(v) if isinstance(v, list) else str(v) for v in fields.values())
        if q.id == 6:
            text += " cm"
        bot.extractor.extract.return_value = ProfileExtractor.clean_result(
            dict(profile=fields, evidence=dict.fromkeys(fields, text)), [text])
        await turn(text)
    assert bot.flow.current is None
    await turn("Review my profile")
    assert manager.pending_confirmation and not manager.finalized
    await turn("Confirm my profile")
    assert manager.finalized
    print("Agent 1", values["name"], manager.output_path)
    return manager.output_path


async def main():
    folder = Path("outputs") / ("two_users_" + uuid4().hex[:8])
    folder.mkdir(parents=True)
    exports = {uid: await onboard(folder, i) for i, uid in enumerate(("dev", "tara"))}
    database = str(folder / "agent2.sqlite3")
    embeddings = EmbeddingService("mock", dimensions=512)
    with closing(Store(database)) as db:
        db.migrate()
        for uid, path in exports.items():
            user = Agent2(db, uid, embeddings)
            data = json.loads(path.read_text(encoding="utf8"))
            assert user.ingest(data) == 1
            assert user.context()["profile"] == data["profile"]
            print("Agent 2 imported and verified", uid)
    with closing(Store(database)) as db:
        users = {uid: Agent2(db, uid, embeddings) for uid in exports}
        for uid, user in users.items():
            assert not users["dev"].matches()
            user.consent(True, True)
        for uid, user in users.items():
            assert not user.matches()
            print(uid, user.turn("open conversation"))
            for answer in ("space" if uid == "dev" else "listening", "an apology",
                           "daily texts", "same city", "protect solo time", "compromise",
                           "talk it through", "consistent actions", "lifestyle pace",
                           "shared views", "moderate", "yes"):
                print(answer, "->", user.turn(answer))
            assert db.one("SELECT state FROM interviews WHERE uid=?", uid)[0] == "confirmed"
        results = {}
        for uid, user in users.items():
            results[uid] = user.matches()
            assert len(results[uid]) == 1
            other = db.one("SELECT other FROM recommendations WHERE uid=? AND token=?",
                           uid, results[uid][0]["recommendationId"])[0]
            assert other in users and other != uid
            print(uid, "->", other, results[uid][0])
        room_id = results["dev"][0]["roomId"]
        assert room_id == results["tara"][0]["roomId"]
        users["dev"].send_chat(room_id, "Hi Tara, excited to connect!")
        users["tara"].send_chat(room_id, "Hi Dev, me too!")
        print("Room", room_id, "messages:", users["dev"].chat_history(room_id))
        (folder / "matches.json").write_text(json.dumps(results, indent=2), encoding="utf8")


if __name__ == "__main__":
    asyncio.run(main())
