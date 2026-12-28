from __future__ import annotations

import json
import os
from pathlib import Path

from optibot.models import ArticleState, SyncState


class StateCorruptionError(RuntimeError):
    """Raised when the persisted sync state file cannot be parsed."""


class StateRepository:
    """Load and atomically save delta-sync metadata (never stores credentials)."""

    def __init__(self, state_file: Path) -> None:
        self.state_file = state_file

    def load(self) -> SyncState:
        if not self.state_file.exists():
            return SyncState()

        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StateCorruptionError(
                f"Failed to read or parse state file {self.state_file}: {exc}"
            ) from exc

        if not isinstance(raw, dict):
            raise StateCorruptionError("State file root must be a JSON object")

        raw_articles = raw.get("articles") or {}
        if not isinstance(raw_articles, dict):
            raise StateCorruptionError("State file 'articles' field must be a JSON object")

        articles: dict[str, ArticleState] = {}
        for url, entry in raw_articles.items():
            if not isinstance(entry, dict):
                raise StateCorruptionError(f"Invalid article state entry for {url}")
            articles[url] = ArticleState(
                article_id=str(entry.get("article_id", "")),
                url=str(entry.get("url", url)),
                slug=str(entry.get("slug", "")),
                title=str(entry.get("title", "")),
                content_hash=str(entry.get("content_hash", "")),
                gemini_document_name=str(entry.get("gemini_document_name", "")),
                updated_at=str(entry.get("updated_at", "")),
                last_synced_at=str(entry.get("last_synced_at", "")),
            )

        return SyncState(
            version=int(raw.get("version", 1)),
            store_id=raw.get("store_id"),
            last_successful_sync_at=raw.get("last_successful_sync_at"),
            articles=articles,
        )

    def save(self, state: SyncState) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": state.version,
            "store_id": state.store_id,
            "last_successful_sync_at": state.last_successful_sync_at,
            "articles": {
                url: {
                    "article_id": art.article_id,
                    "url": art.url,
                    "slug": art.slug,
                    "title": art.title,
                    "content_hash": art.content_hash,
                    "gemini_document_name": art.gemini_document_name,
                    "updated_at": art.updated_at,
                    "last_synced_at": art.last_synced_at,
                }
                for url, art in sorted(state.articles.items())
            },
        }
        tmp_file = self.state_file.with_suffix(f"{self.state_file.suffix}.tmp")
        tmp_file.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        os.replace(tmp_file, self.state_file)
