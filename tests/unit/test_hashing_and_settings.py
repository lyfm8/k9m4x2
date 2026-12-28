from __future__ import annotations

import logging
from pathlib import Path

import pytest

from optibot.config.settings import OPTIBOT_SYSTEM_PROMPT, load_settings
from optibot.utils.hashing import compute_content_hash
from optibot.utils.logging_config import SecretRedactingFilter, configure_logging


EXPECTED_PROMPT = (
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


def test_system_prompt_matches_verbatim_requirement() -> None:
    assert OPTIBOT_SYSTEM_PROMPT == EXPECTED_PROMPT


def test_compute_content_hash_is_deterministic_across_line_endings() -> None:
    unix_text = "# Title\n\nBody text\nArticle URL: https://support.optisigns.com/a\n"
    windows_text = unix_text.replace("\n", "\r\n")
    assert compute_content_hash(unix_text) == compute_content_hash(windows_text)
    assert len(compute_content_hash(unix_text)) == 64


def test_compute_content_hash_changes_when_content_changes() -> None:
    h1 = compute_content_hash("Step 1: Open OptiSigns")
    h2 = compute_content_hash("Step 1: Open OptiSigns Portal")
    assert h1 != h2


def test_load_settings_prefers_api_key_and_supports_gemini_api_key_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "fallback-secret")
    settings = load_settings(env_file=tmp_path / "missing.env")
    assert settings.api_key == "fallback-secret"

    monkeypatch.setenv("API_KEY", "primary-secret")
    settings_primary = load_settings(env_file=tmp_path / "missing.env")
    assert settings_primary.api_key == "primary-secret"


def test_secret_redacting_filter_masks_api_keys_in_logs(tmp_path: Path) -> None:
    secret = "dummy-redaction-token-987654321"
    logger, log_file = configure_logging(tmp_path, secrets=[secret])
    logger.info("Connecting with key %s", secret)
    logger.warning(f"Raw message containing {secret}")

    for handler in logger.handlers:
        handler.flush()

    content = log_file.read_text(encoding="utf-8")
    assert secret not in content
    assert "[REDACTED]" in content

    filt = SecretRedactingFilter([secret])
    rec = logging.LogRecord("test", logging.INFO, "", 1, "token=%s", (secret,), None)
    assert filt.filter(rec) is True
    assert secret not in rec.getMessage()
