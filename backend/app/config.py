from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "intelligence.db"

load_dotenv(BASE_DIR / ".env")


def mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}...{secret[-4:]}"


def get_env_defaults() -> dict[str, str]:
    return {
        "gemini_api_key": os.getenv("GEMINI_API_KEY", "").strip(),
        "ai_provider": os.getenv("AI_PROVIDER", "auto").strip() or "auto",
        "openai_base_url": os.getenv("OPENAI_BASE_URL", "").strip(),
        "openai_api_key": os.getenv("OPENAI_API_KEY", "").strip(),
        "openai_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        "poll_interval_sec": os.getenv("POLL_INTERVAL_SECONDS", "120").strip() or "120",
    }
