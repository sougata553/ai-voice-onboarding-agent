import argparse
from contextlib import closing
import json
from pathlib import Path
from dotenv import load_dotenv
from app.agent2.service import Agent2
from app.agent3.coach import Agent3
from app.database.connection import Store


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Trusted local Agent 2 console")
    parser.add_argument("--user")
    parser.add_argument("action", choices=["migrate", "import", "consent", "context",
                                          "chat", "matches", "rooms", "send", "messages",
                                          "coach", "feedback", "block", "delete", "turn", "preference"])
    parser.add_argument("args", nargs="*")
    opts = parser.parse_args()
    args = opts.args
    with closing(Store()) as db:
        execute(db, parser, opts, args)


def execute(db, parser, opts, args):
    if opts.action == "migrate":
        db.migrate()
        return
    if not opts.user:
        parser.error("Supply --user before the action")
    agent = Agent2(db, opts.user)
    if opts.action == "import" and len(args) == 1:
        print("Version", agent.ingest(json.loads(Path(args[0]).read_text(encoding="utf-8-sig"))))
    elif opts.action == "consent" and args in (["yes", "yes"], ["yes", "no"], ["no", "no"]):
        agent.consent(*(x == "yes" for x in args))
    elif opts.action == "context":
        print(json.dumps(agent.context(" ".join(args)), indent=2, ensure_ascii=False))
    elif opts.action == "matches":
        print(json.dumps(agent.matches(), indent=2))
    elif opts.action == "rooms":
        print(json.dumps(agent.rooms(), indent=2))
    elif opts.action == "send" and len(args) >= 2:
        print(json.dumps(agent.send_chat(args[0], " ".join(args[1:])), indent=2))
    elif opts.action == "messages" and len(args) == 1:
        print(json.dumps(agent.chat_history(args[0]), indent=2))
    elif opts.action == "coach" and len(args) >= 2:
        print(Agent3(db, opts.user).turn(args[0], " ".join(args[1:])))
    elif opts.action == "feedback" and len(args) >= 2:
        print(json.dumps(Agent3(db, opts.user).submit_feedback(args[0], args[1], " ".join(args[2:]) or None), indent=2))
    elif opts.action == "preference":
        print(agent.preference_turn(" ".join(args)))
    elif opts.action == "turn":
        print(agent.turn(" ".join(args)))
    elif opts.action == "block" and len(args) == 1:
        agent.block(args[0])
    elif opts.action == "delete" and args == ["confirm"]:
        agent.delete()
    elif opts.action == "chat":
        print(agent.turn("open conversation"))
        while True:
            text = input("> ")
            try:
                print(agent.turn(text))
            except ValueError as error:
                print(error)
            if text.lower() in ("pause", "stop", "decline"):
                break
    else:
        parser.error("Check command arguments")


if __name__ == "__main__":
    main()
