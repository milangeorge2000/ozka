"""Settings, read from the environment or Ozka's .env file."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PACKAGE = Path(__file__).resolve().parent
SKILLS_DIR = PACKAGE / "skills"
# Where .env and logs/ live: the source checkout, or ~/.ozka when installed from a release.
HOME = PACKAGE.parent if (PACKAGE.parent / "pyproject.toml").exists() else Path.home() / ".ozka"
load_dotenv(HOME / ".env")


def _env(name: str, default: str):
    return field(default_factory=lambda: os.environ.get(name, default))


@dataclass(frozen=True)
class Settings:
    main_model: str = _env("OZKA_MAIN_MODEL", "nvidia:qwen/qwen4-35b-a3b")
    cheap_model: str = _env("OZKA_CHEAP_MODEL", "nvidia:qwen/qwen4-35b-a3b")
    # Context limits, in tokens. The library default (85% of the window) is far
    # too late on 1M-token models.
    trim_at: int = 50_000
    compact_at: int = 100_000
    keep_recent: int = 20_000
    # Hard stops, so a confused model cannot loop forever.
    max_main_calls: int = 40
    max_subagent_calls: int = 15
    command_timeout: int = 120
