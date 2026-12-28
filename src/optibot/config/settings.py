from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Verbatim system prompt required by the OptiSigns take-home test specification.
OPTIBOT_SYSTEM_PROMPT = (
    "You are OptiBot, the customer-support bot for OptiSigns.com.\n"
    "\n"
    "• Tone: helpful, factual, concise.\n"
    "\n"
    "• Only answer using the uploaded docs.\n"
    "\n"
    "• Max 5 bullet points; else link to the doc.\n"
    "\n"
    '• Cite up to 3 "Article URL:" lines per reply.'
)


@dataclass(frozen=True)
class Settings:
    api_key: str
    gemini_store_id: str | None
    gemini_store_display_name: str
    gemini_model: str
    zendesk_base_url: str
    max_articles: int
    chunk_max_tokens: int
    chunk_overlap_tokens: int
    data_dir: Path
    state_file: Path
    log_dir: Path
    request_timeout_seconds: int = 30
    operation_timeout_seconds: int = 180
    poll_interval_seconds: float = 1.0
    max_retries: int = 3
    retry_backoff_base: float = 1.5
    upload_workers: int = 4


def _parse_int(value: str | None, default: int) -> int:
    if value is None or not value.strip():
        return default
    return int(value.strip())


def load_settings(env_file: Path | None = None) -> Settings:
    target_env = env_file if env_file is not None else Path(".env")
    if target_env.exists():
        load_dotenv(dotenv_path=target_env, override=False)

    api_key = (os.getenv("API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    store_id = (os.getenv("GEMINI_STORE_ID") or "").strip() or None

    return Settings(
        api_key=api_key,
        gemini_store_id=store_id,
        gemini_store_display_name=(
            os.getenv("GEMINI_STORE_DISPLAY_NAME") or "optibot-kb"
        ).strip(),
        gemini_model=(os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip(),
        zendesk_base_url=(
            os.getenv("ZENDESK_BASE_URL") or "https://support.optisigns.com"
        )
        .strip()
        .rstrip("/"),
        max_articles=_parse_int(os.getenv("MAX_ARTICLES"), 0),
        chunk_max_tokens=_parse_int(os.getenv("CHUNK_MAX_TOKENS"), 400),
        chunk_overlap_tokens=_parse_int(os.getenv("CHUNK_OVERLAP_TOKENS"), 50),
        data_dir=Path((os.getenv("DATA_DIR") or "data/articles").strip()),
        state_file=Path((os.getenv("STATE_FILE") or "state/sync_state.json").strip()),
        log_dir=Path((os.getenv("LOG_DIR") or "logs").strip()),
        request_timeout_seconds=_parse_int(os.getenv("REQUEST_TIMEOUT_SECONDS"), 30),
        operation_timeout_seconds=_parse_int(
            os.getenv("OPERATION_TIMEOUT_SECONDS"), 180
        ),
        max_retries=_parse_int(os.getenv("MAX_RETRIES"), 3),
        upload_workers=max(1, _parse_int(os.getenv("UPLOAD_WORKERS"), 4)),
    )
