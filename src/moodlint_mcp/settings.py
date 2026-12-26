"""Paths and options, configurable via `.env` or environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from moodlint.config import DEFAULT_DELAY, DEFAULT_INSTITUTION

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HOME_DIR = Path(os.getenv("MOODLINT_HOME", Path.home() / ".moodlint"))
ENV_FILE = Path(os.getenv("MOODLINT_ENV_FILE", PROJECT_ROOT / ".env")).expanduser()
"""`.env` file holding CAS credentials (`LOGIN` and `PASSWORD`)."""


def load_env(*, override: bool = False) -> None:
    """Load environment variables from `.env` (project root or `MOODLINT_ENV_FILE`)."""
    if ENV_FILE.exists():
        load_dotenv(ENV_FILE, override=override)
    fallback = HOME_DIR / ".env"
    if fallback != ENV_FILE and fallback.exists():
        load_dotenv(fallback, override=False)


load_env()

SESSION_FILE = Path(os.getenv("MOODLINT_SESSION", HOME_DIR / "session.json")).expanduser()
"""Session cookies (Moodle + IdP + CAS). Shared with the `moodlint` CLI."""

DOWNLOAD_DIR = Path(os.getenv("MOODLINT_DOWNLOAD_DIR", Path.home() / "Moodle")).expanduser()
INSTITUTION = os.getenv("MOODLINT_INSTITUTION", DEFAULT_INSTITUTION)
DELAY = max(0.3, float(os.getenv("MOODLINT_DELAY", DEFAULT_DELAY)))
