from __future__ import annotations

from pathlib import Path
import pytest

from optibot.models import ArticleState, MarkdownDocument, SyncState
from optibot.storage.file_repository import FileRepository
from optibot.storage.state_repository import StateCorruptionError, StateRepository


def test_state_repository_returns_empty_state_when_file_missing(tmp_path: Path) -> None:
    repo = StateRepository(tmp_path / "sync_state.json")
    state = repo.load()
    assert state.store_id is None
    assert state.articles == {}
    assert state.version == 1


def test_state_repository_roundtrip_serialization(tmp_path: Path) -> None:
    state_file = tmp_path / "state" / "sync_state.json"
    repo = StateRepository(state_file)
    original = SyncState(
        version=1,
        store_id="fileSearchStores/store-123",
        last_successful_sync_at="2026-12-28T10:00:00Z",
        articles={
            "https://support.optisigns.com/hc/en-us/articles/1-yt": ArticleState(
                article_id="1",
                url="https://support.optisigns.com/hc/en-us/articles/1-yt",
                slug="how-to-use-youtube",
                title="How to Use YouTube",
                content_hash="abc123",
                gemini_document_name="fileSearchStores/store-123/documents/doc-1",
                updated_at="2026-11-25T18:07:32Z",
                last_synced_at="2026-12-28T10:00:00Z",
            )
        },
    )

    repo.save(original)
    loaded = repo.load()
    assert loaded == original


def test_state_repository_raises_on_corrupted_json(tmp_path: Path) -> None:
    state_file = tmp_path / "sync_state.json"
    state_file.write_text("{not valid json", encoding="utf-8")
    repo = StateRepository(state_file)
    with pytest.raises(StateCorruptionError):
        repo.load()


def test_file_repository_saves_markdown_with_slug_and_handles_collisions(
    tmp_path: Path,
) -> None:
    repo = FileRepository(tmp_path / "articles")
    doc1 = MarkdownDocument(
        article_id="101",
        title="Setup Guide",
        slug="setup-guide",
        url="https://support.optisigns.com/hc/en-us/articles/101-setup",
        markdown="# Setup Guide\n\nBody 1\n\nArticle URL: https://support.optisigns.com/hc/en-us/articles/101-setup\n",
        content_hash="hash1",
        updated_at="2026-11-01T00:00:00Z",
    )
    doc2 = MarkdownDocument(
        article_id="202",
        title="Setup Guide",
        slug="setup-guide",
        url="https://support.optisigns.com/hc/en-us/articles/202-setup",
        markdown="# Setup Guide\n\nBody 2\n\nArticle URL: https://support.optisigns.com/hc/en-us/articles/202-setup\n",
        content_hash="hash2",
        updated_at="2026-11-02T00:00:00Z",
    )

    saved = repo.save_documents([doc1, doc2])
    assert len(saved) == 2
    assert saved[0].name == "setup-guide.md"
    assert saved[1].name == "setup-guide-202.md"
    assert saved[0].read_text(encoding="utf-8") == doc1.markdown
    assert saved[1].read_text(encoding="utf-8") == doc2.markdown
