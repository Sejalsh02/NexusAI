"""Centralized application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Configuration for Nexus API, model selection, storage, and upload limits."""

    nexus_api_key: str
    nexus_base_url: str
    model_criteria: str
    model_extraction: str
    model_vision: str
    model_patient_message: str
    model_stt: str
    model_tts: str
    tts_voice: str
    db_path: Path
    data_dir: Path
    max_upload_bytes: int
    rate_limit_per_min: int


def get_settings() -> Settings:
    """Read current environment settings (re-read safely for tests or runtime)."""
    load_dotenv(ROOT_DIR / ".env", override=False)
    max_mb = int(os.getenv("MAX_UPLOAD_MB", "5"))
    db_raw = os.getenv("DATABASE_URL", "sqlite:///./trialbridge.db")
    if db_raw.startswith("sqlite:///"):
        rel_path = db_raw.replace("sqlite:///", "", 1)
        db_path = (ROOT_DIR / rel_path).resolve()
    else:
        db_path = (ROOT_DIR / "trialbridge.db").resolve()

    data_dir = ROOT_DIR / "data"
    return Settings(
        nexus_api_key=os.getenv("NEXUS_API_KEY", "").strip(),
        nexus_base_url=os.getenv("NEXUS_API_BASE_URL", "https://nexusapi.navigatelabs.ai/v1").strip(),
        model_criteria=os.getenv("NEXUS_MODEL_CRITERIA", "nova-micro").strip(),
        model_extraction=os.getenv("NEXUS_MODEL_EXTRACTION", "gemma-4-e2b").strip(),
        model_vision=os.getenv("NEXUS_MODEL_VISION", "gemma-4-e2b").strip(),
        model_patient_message=os.getenv("NEXUS_MODEL_PATIENT_MESSAGE", "nova-micro").strip(),
        model_stt=os.getenv("NEXUS_MODEL_STT", "whisper-1").strip(),
        model_tts=os.getenv("NEXUS_MODEL_TTS", "polly-standard").strip(),
        tts_voice=os.getenv("NEXUS_TTS_VOICE", "Joanna").strip(),
        db_path=db_path,
        data_dir=data_dir,
        max_upload_bytes=max_mb * 1024 * 1024,
        rate_limit_per_min=int(os.getenv("RATE_LIMIT_PER_MIN", "30")),
    )

