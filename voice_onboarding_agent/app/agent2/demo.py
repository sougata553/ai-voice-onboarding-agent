"""Generate examples from synthetic input only, using a disposable in-memory DB."""
import json
from pathlib import Path
from app.agent2.service import Agent2
from app.database.connection import Store
from app.rag.embedding_service import EmbeddingService


def main():
    folder = Path(__file__).resolve().parents[2] / "docs" / "agent2"
    db = Store(":memory:")
    db.migrate()
    for user in ("demo-b", "demo-a"):
        agent = Agent2(db, user, EmbeddingService("mock", dimensions=512))
        agent.ingest(json.loads((folder / (user + ".json")).read_text()))
        agent.consent(True, True)
        for text in ("resume", "relaxed", "change communication daily calls",
                     "require smoking no", "confirm preference", "finish", "yes"):
            print(agent.preference_turn(text))
    for user in ("demo-b", "demo-a"):
        agent = Agent2(db, user, EmbeddingService("mock", dimensions=512))
        for text in ("open conversation", "listening", "an apology", "calls", "same city",
                     "protect solo time", "compromise", "skip", "yes"):
            print(agent.turn(text))
    for name, data in [("enriched", agent.context()["preferences"]), ("matches", agent.matches())]:
        print(json.dumps(data, indent=2))
        (folder / (name + ".json")).write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
    db.close()


if __name__ == "__main__":
    main()
