from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from optibot.models import (
    ArticleCollectionResult,
    ArticleState,
    MarkdownDocument,
    StoreStats,
    SyncState,
    UploadResult,
)
from optibot.services.gemini_service import GeminiUploadError
from optibot.services.sync_service import SyncService, format_summary
from optibot.storage.state_repository import StateRepository


def _make_doc(
    tmp_path: Path,
    article_id: str,
    slug: str,
    url: str,
    content_hash: str,
    title: str = "Sample Article",
) -> MarkdownDocument:
    path = tmp_path / f"{slug}.md"
    md = f"# {title}\n\nHash={content_hash}\n\nArticle URL: {url}\n"
    path.write_text(md, encoding="utf-8")
    return MarkdownDocument(
        article_id=article_id,
        title=title,
        slug=slug,
        url=url,
        markdown=md,
        content_hash=content_hash,
        updated_at="2026-12-01T00:00:00Z",
        file_path=path,
    )


def _mock_gemini(store_id: str = "fileSearchStores/store-1") -> MagicMock:
    gemini = MagicMock()
    gemini.ensure_store.return_value = store_id
    gemini.get_store_stats.return_value = StoreStats(
        store_id=store_id, active_documents_count=2
    )
    return gemini


def test_sync_service_detects_added_updated_skipped_and_replaces_safely(
    tmp_path: Path,
) -> None:
    state_repo = StateRepository(tmp_path / "state" / "sync_state.json")
    state_repo.save(
        SyncState(
            version=1,
            store_id="fileSearchStores/store-1",
            articles={
                "https://support.optisigns.com/a": ArticleState(
                    article_id="1",
                    url="https://support.optisigns.com/a",
                    slug="article-a",
                    title="Article A",
                    content_hash="hash-a-v1",
                    gemini_document_name="fileSearchStores/store-1/documents/doc-a-v1",
                ),
                "https://support.optisigns.com/b": ArticleState(
                    article_id="2",
                    url="https://support.optisigns.com/b",
                    slug="article-b",
                    title="Article B",
                    content_hash="hash-b-v1",
                    gemini_document_name="fileSearchStores/store-1/documents/doc-b-v1",
                ),
            },
        )
    )

    doc_a_unchanged = _make_doc(
        tmp_path, "1", "article-a", "https://support.optisigns.com/a", "hash-a-v1"
    )
    doc_b_updated = _make_doc(
        tmp_path, "2", "article-b", "https://support.optisigns.com/b", "hash-b-v2"
    )
    doc_c_new = _make_doc(
        tmp_path, "3", "article-c", "https://support.optisigns.com/c", "hash-c-v1"
    )

    article_service = MagicMock()
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=[doc_a_unchanged, doc_b_updated, doc_c_new],
        saved_paths=[doc_a_unchanged.file_path, doc_b_updated.file_path, doc_c_new.file_path],  # type: ignore[list-item]
        total_raw=3,
        skipped_reasons=[],
        is_complete_catalog=True,
    )

    call_order: list[str] = []
    gemini = _mock_gemini()

    def fake_upload(store_id: str, file_path: Path, display_name: str, custom_metadata=None) -> UploadResult:
        call_order.append(f"upload:{display_name}")
        return UploadResult(
            document_name=f"{store_id}/documents/{display_name}-new",
            parent=store_id,
        )

    def fake_delete(document_name: str) -> None:
        call_order.append(f"delete:{document_name}")

    gemini.upload_document.side_effect = fake_upload
    gemini.delete_document.side_effect = fake_delete

    sync = SyncService(
        article_service=article_service,
        gemini_service=gemini,
        state_repository=state_repo,
        store_display_name="optibot-kb",
    )

    summary = sync.run()
    assert summary.status == "SUCCESS"
    assert summary.total_scanned == 3
    assert summary.added == 1
    assert summary.updated == 1
    assert summary.skipped == 1
    assert summary.deleted == 0
    assert summary.failed == 0
    assert summary.uploaded_files == 2

    # For updated article-b, upload MUST occur BEFORE deleting old doc-b-v1.
    assert call_order.index("upload:article-b") < call_order.index(
        "delete:fileSearchStores/store-1/documents/doc-b-v1"
    )

    persisted = state_repo.load()
    assert persisted.articles["https://support.optisigns.com/b"].content_hash == "hash-b-v2"
    assert (
        persisted.articles["https://support.optisigns.com/b"].gemini_document_name
        == "fileSearchStores/store-1/documents/article-b-new"
    )
    assert "https://support.optisigns.com/c" in persisted.articles

    rendered = format_summary(summary)
    assert "OPTIBOT DAILY JOB SUMMARY" in rendered
    assert "Execution status: SUCCESS" in rendered
    assert "Added: 1" in rendered
    assert "Updated: 1" in rendered
    assert "Skipped: 1" in rendered
    assert "Store ID: fileSearchStores/store-1" in rendered


def test_sync_service_keeps_old_document_when_update_upload_fails(
    tmp_path: Path,
) -> None:
    state_repo = StateRepository(tmp_path / "state" / "sync_state.json")
    state_repo.save(
        SyncState(
            version=1,
            store_id="fileSearchStores/store-1",
            articles={
                "https://support.optisigns.com/b": ArticleState(
                    article_id="2",
                    url="https://support.optisigns.com/b",
                    slug="article-b",
                    title="Article B",
                    content_hash="hash-b-v1",
                    gemini_document_name="fileSearchStores/store-1/documents/doc-b-v1",
                )
            },
        )
    )

    doc_b_updated = _make_doc(
        tmp_path, "2", "article-b", "https://support.optisigns.com/b", "hash-b-v2"
    )
    article_service = MagicMock()
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=[doc_b_updated],
        saved_paths=[doc_b_updated.file_path],  # type: ignore[list-item]
        total_raw=1,
        skipped_reasons=[],
        is_complete_catalog=True,
    )

    gemini = _mock_gemini()
    gemini.upload_document.side_effect = GeminiUploadError("upload failed")

    sync = SyncService(
        article_service=article_service,
        gemini_service=gemini,
        state_repository=state_repo,
    )

    summary = sync.run()
    assert summary.status == "FAILED"
    assert summary.failed == 1
    assert summary.updated == 0
    gemini.delete_document.assert_not_called()

    persisted = state_repo.load()
    assert persisted.articles["https://support.optisigns.com/b"].content_hash == "hash-b-v1"
    assert (
        persisted.articles["https://support.optisigns.com/b"].gemini_document_name
        == "fileSearchStores/store-1/documents/doc-b-v1"
    )


def test_sync_service_only_deletes_removed_articles_on_complete_catalog(
    tmp_path: Path,
) -> None:
    state_repo = StateRepository(tmp_path / "state" / "sync_state.json")
    initial_articles = {
        "https://support.optisigns.com/keep": ArticleState(
            article_id="1",
            url="https://support.optisigns.com/keep",
            slug="keep",
            title="Keep",
            content_hash="h1",
            gemini_document_name="fileSearchStores/store-1/documents/keep-1",
        ),
        "https://support.optisigns.com/gone": ArticleState(
            article_id="2",
            url="https://support.optisigns.com/gone",
            slug="gone",
            title="Gone",
            content_hash="h2",
            gemini_document_name="fileSearchStores/store-1/documents/gone-2",
        ),
    }
    state_repo.save(
        SyncState(version=1, store_id="fileSearchStores/store-1", articles=dict(initial_articles))
    )

    doc_keep = _make_doc(tmp_path, "1", "keep", "https://support.optisigns.com/keep", "h1")
    article_service = MagicMock()
    gemini = _mock_gemini()

    # Partial catalog (e.g., max_articles capped) -> MUST NOT delete missing URL!
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=[doc_keep],
        saved_paths=[doc_keep.file_path],  # type: ignore[list-item]
        total_raw=1,
        skipped_reasons=[],
        is_complete_catalog=False,
    )
    sync = SyncService(article_service=article_service, gemini_service=gemini, state_repository=state_repo)
    partial_summary = sync.run()
    assert partial_summary.deleted == 0
    gemini.delete_document.assert_not_called()

    # Complete catalog -> deletes confirmed removed article
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=[doc_keep],
        saved_paths=[doc_keep.file_path],  # type: ignore[list-item]
        total_raw=1,
        skipped_reasons=[],
        is_complete_catalog=True,
    )
    full_summary = sync.run()
    assert full_summary.deleted == 1
    gemini.delete_document.assert_called_once_with("fileSearchStores/store-1/documents/gone-2")
    assert "https://support.optisigns.com/gone" not in state_repo.load().articles


def test_sync_service_surfaces_state_persistence_failure(tmp_path: Path) -> None:
    doc_new = _make_doc(tmp_path, "1", "new-doc", "https://support.optisigns.com/new", "h-new")
    article_service = MagicMock()
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=[doc_new],
        saved_paths=[doc_new.file_path],  # type: ignore[list-item]
        total_raw=1,
        skipped_reasons=[],
        is_complete_catalog=True,
    )

    gemini = _mock_gemini()
    gemini.upload_document.return_value = UploadResult(
        document_name="fileSearchStores/store-1/documents/new-doc-1",
        parent="fileSearchStores/store-1",
    )

    state_repo = MagicMock(spec=StateRepository)
    state_repo.load.return_value = SyncState(version=1, store_id="fileSearchStores/store-1")
    state_repo.save.side_effect = OSError("disk full")

    sync = SyncService(
        article_service=article_service,
        gemini_service=gemini,
        state_repository=state_repo,
    )

    with pytest.raises(OSError, match="disk full"):
        sync.run()


def test_sync_service_supports_parallel_upload_workers_safely(tmp_path: Path) -> None:
    state_repo = StateRepository(tmp_path / "state" / "sync_state.json")
    docs = [
        _make_doc(
            tmp_path,
            str(i),
            f"article-{i}",
            f"https://support.optisigns.com/{i}",
            f"hash-{i}",
        )
        for i in range(6)
    ]

    article_service = MagicMock()
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=docs,
        saved_paths=[d.file_path for d in docs],  # type: ignore[misc]
        total_raw=6,
        skipped_reasons=[],
        is_complete_catalog=True,
    )

    gemini = _mock_gemini()
    gemini.upload_document.side_effect = lambda store_id, file_path, display_name, custom_metadata=None: UploadResult(
        document_name=f"{store_id}/documents/{display_name}",
        parent=store_id,
    )

    sync = SyncService(
        article_service=article_service,
        gemini_service=gemini,
        state_repository=state_repo,
        upload_workers=3,
    )
    summary = sync.run()
    assert summary.status == "SUCCESS"
    assert summary.added == 6
    assert summary.uploaded_files == 6
    assert len(state_repo.load().articles) == 6
