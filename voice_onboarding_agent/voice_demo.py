"""Run with python voice_demo.py console. Use fictional adults only."""
import os
from pathlib import Path

from agent import cli, server

if __name__ == "__main__":
    os.environ["SIMRAN_VOICE_DEMO"] = "1"
    os.environ["AGENT2_PROVIDER"] = "mock"
    os.environ["AGENT2_DATABASE_URL"] = str(
        Path(__file__).resolve().parent / "outputs" / "voice_demo.sqlite3"
    )
    cli.run_app(server)
