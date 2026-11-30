"""All settings come from environment variables, with safe defaults."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    mock_llm: bool
    world_path: Path
    database_path: Path
    turn_log_path: Path
    host: str
    port: int


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        mock_llm=env("MOCK_LLM", "0") == "1",
        world_path=Path(env("WORLD_PATH") or ROOT / "world.yaml"),
        database_path=Path(env("DATABASE_PATH") or ROOT / "data" / "game.db"),
        turn_log_path=Path(env("TURN_LOG_PATH") or ROOT / "logs" / "turns.jsonl"),
        host=env("HOST") or "0.0.0.0",
        port=int(env("PORT") or 8000),
    )
