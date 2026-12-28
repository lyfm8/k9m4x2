from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from optibot.main import run_cli
from optibot.models import (
    ArticleCollectionResult,
    ArticleState,
    AskResult,
    MarkdownDocument,
    ParsedArticle,
    StoreStats,
    SyncState,
    UploadResult,
)
from optibot.scraper.markdown_converter import convert_article_to_markdown
from optibot.services.gemini_service import (
    GeminiAuthError,
    GeminiQuotaError,
    GeminiService,
)
from optibot.services.sync_service import SyncService
from optibot.storage.state_repository import StateRepository


def test_markdown_converter_preserves_multi_level_headings_without_duplicate_h1() -> None:
    article = ParsedArticle(
        article_id="77",
        title="Multi Heading Guide",
        slug="multi-heading-guide",
        url="https://support.optisigns.com/hc/en-us/articles/77-multi",
        cleaned_html=(
            "<h1>Multi Heading Guide</h1>"
            "<h2>Section A</h2><p>Alpha</p>"
            "<h3>Subsection A.1</h3><p>Beta</p>"
            "<h4>Detail</h4><p>Gamma</p>"
        ),
    )
    doc = convert_article_to_markdown(article)
    assert doc.markdown.count("# Multi Heading Guide") == 1
    assert "## Section A" in doc.markdown
    assert "### Subsection A.1" in doc.markdown
    assert "#### Detail" in doc.markdown


def test_gemini_delete_document_ignores_404_not_found() -> None:
    class NotFoundErr(Exception):
        code = 404

    client = MagicMock()
    client.file_search_stores.documents.delete.side_effect = NotFoundErr("not found")
    service = GeminiService(client=client, sleep_fn=lambda _: None)

    # Should not raise when document was already deleted remotely.
    service.delete_document("fileSearchStores/s1/documents/missing")


def test_sync_service_stops_gracefully_on_quota_exhausted_and_preserves_checkpoint(
    tmp_path: Path,
) -> None:
    state_repo = StateRepository(tmp_path / "state" / "sync_state.json")

    def _doc(idx: int) -> MarkdownDocument:
        p = tmp_path / f"doc-{idx}.md"
        p.write_text(f"# Doc {idx}\n\nArticle URL: https://support.optisigns.com/{idx}\n", encoding="utf-8")
        return MarkdownDocument(
            article_id=str(idx),
            title=f"Doc {idx}",
            slug=f"doc-{idx}",
            url=f"https://support.optisigns.com/{idx}",
            markdown=p.read_text(encoding="utf-8"),
            content_hash=f"hash-{idx}",
            file_path=p,
        )

    docs = [_doc(1), _doc(2), _doc(3)]
    article_service = MagicMock()
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=docs,
        saved_paths=[d.file_path for d in docs],  # type: ignore[misc]
        total_raw=3,
        skipped_reasons=[],
        is_complete_catalog=True,
    )

    gemini = MagicMock()
    gemini.ensure_store.return_value = "fileSearchStores/s1"
    gemini.get_store_stats.return_value = StoreStats(store_id="fileSearchStores/s1", active_documents_count=1)
    gemini.upload_document.side_effect = [
        UploadResult(document_name="fileSearchStores/s1/documents/doc-1", parent="fileSearchStores/s1"),
        GeminiQuotaError("429 RESOURCE_EXHAUSTED"),
    ]

    sync = SyncService(
        article_service=article_service,
        gemini_service=gemini,
        state_repository=state_repo,
    )
    summary = sync.run()

    assert summary.status == "FAILED"
    assert summary.added == 1
    assert summary.failed == 2
    # Should NOT keep hammering Gemini API for doc-3 after quota exhaustion.
    assert gemini.upload_document.call_count == 2
    # First succeeded upload is safely checkpointed; failed ones are NOT in state.
    saved = state_repo.load()
    assert "https://support.optisigns.com/1" in saved.articles
    assert "https://support.optisigns.com/2" not in saved.articles
    assert "https://support.optisigns.com/3" not in saved.articles


def test_sync_service_fails_fast_on_auth_error(tmp_path: Path) -> None:
    p = tmp_path / "doc.md"
    p.write_text("# Doc\n", encoding="utf-8")
    doc = MarkdownDocument(
        article_id="1",
        title="Doc",
        slug="doc",
        url="https://support.optisigns.com/1",
        markdown="# Doc\n",
        content_hash="h1",
        file_path=p,
    )
    article_service = MagicMock()
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=[doc],
        saved_paths=[p],
        total_raw=1,
        skipped_reasons=[],
        is_complete_catalog=True,
    )
    gemini = MagicMock()
    gemini.ensure_store.return_value = "fileSearchStores/s1"
    gemini.upload_document.side_effect = GeminiAuthError("Invalid key")

    sync = SyncService(
        article_service=article_service,
        gemini_service=gemini,
        state_repository=StateRepository(tmp_path / "sync_state.json"),
    )
    with pytest.raises(GeminiAuthError):
        sync.run()


def test_sync_service_bulk_deletion_safety_guard(tmp_path: Path) -> None:
    state_repo = StateRepository(tmp_path / "sync_state.json")
    articles = {
        f"https://support.optisigns.com/{i}": ArticleState(
            article_id=str(i),
            url=f"https://support.optisigns.com/{i}",
            slug=f"doc-{i}",
            title=f"Doc {i}",
            content_hash=f"h-{i}",
            gemini_document_name=f"fileSearchStores/s1/documents/doc-{i}",
        )
        for i in range(12)
    }
    state_repo.save(SyncState(version=1, store_id="fileSearchStores/s1", articles=articles))

    # Only 2 articles returned (> 50% missing) -> safety guard prevents mass delete.
    kept_docs = []
    for i in range(2):
        p = tmp_path / f"doc-{i}.md"
        p.write_text(f"# Doc {i}\n", encoding="utf-8")
        kept_docs.append(
            MarkdownDocument(
                article_id=str(i),
                title=f"Doc {i}",
                slug=f"doc-{i}",
                url=f"https://support.optisigns.com/{i}",
                markdown=f"# Doc {i}\n",
                content_hash=f"h-{i}",
                file_path=p,
            )
        )

    article_service = MagicMock()
    article_service.collect_articles.return_value = ArticleCollectionResult(
        documents=kept_docs,
        saved_paths=[d.file_path for d in kept_docs],  # type: ignore[misc]
        total_raw=2,
        skipped_reasons=[],
        is_complete_catalog=True,
    )
    gemini = MagicMock()
    gemini.ensure_store.return_value = "fileSearchStores/s1"
    gemini.get_store_stats.return_value = StoreStats(store_id="fileSearchStores/s1")

    sync = SyncService(article_service=article_service, gemini_service=gemini, state_repository=state_repo)
    summary = sync.run()
    assert summary.deleted == 0
    gemini.delete_document.assert_not_called()


def test_cli_returns_nonzero_when_api_key_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("STATE_FILE", str(tmp_path / "state" / "sync_state.json"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))

    # Mock scraper so test stays offline and fast before hitting missing API key check.
    monkeypatch.setattr(
        "optibot.main.ZendeskClient.fetch_articles",
        lambda self, max_articles=0: ([], True),
    )

    exit_code = run_cli([])
    assert exit_code == 1


def test_cli_sanity_check_writes_report_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("API_KEY", "fake-test-key")
    monkeypatch.setenv("GEMINI_STORE_ID", "fileSearchStores/store-test")
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("STATE_FILE", str(tmp_path / "state" / "sync_state.json"))

    fake_gemini = MagicMock()
    fake_gemini.ask.side_effect = [
        AskResult(
            question="How do I add a YouTube video?",
            answer="• Go to Files/Assets > Apps > YouTube.\nArticle URL: https://support.optisigns.com/hc/en-us/articles/360051014713",
            cited_urls=["https://support.optisigns.com/hc/en-us/articles/360051014713"],
            grounding_sources=["how-to-use-youtube-with-optisigns"],
            model="gemini-2.5-flash-lite",
            store_id="fileSearchStores/store-test",
        ),
        AskResult(
            question="What is the private Wi-Fi password for OptiSigns headquarters?",
            answer="The uploaded documents do not contain that information.",
            cited_urls=[],
            grounding_sources=[],
            model="gemini-2.5-flash-lite",
            store_id="fileSearchStores/store-test",
        ),
    ]
    monkeypatch.setattr("optibot.main._build_gemini_service", lambda settings: fake_gemini)

    exit_code = run_cli(["--sanity-check"])
    assert exit_code == 0

    report = json.loads((tmp_path / "logs" / "sanity_check.json").read_text(encoding="utf-8"))
    assert len(report) == 2
    assert report[0]["cited_urls"] == [
        "https://support.optisigns.com/hc/en-us/articles/360051014713"
    ]
    assert report[1]["cited_urls"] == []


def test_cli_default_daily_sync_writes_summary_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("API_KEY", "fake-test-key")
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("STATE_FILE", str(tmp_path / "state" / "sync_state.json"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data" / "articles"))

    from optibot.models import RawArticle

    monkeypatch.setattr(
        "optibot.main.ZendeskClient.fetch_articles",
        lambda self, max_articles=0: (
            [
                RawArticle(
                    article_id="360051014713",
                    title="How to Use YouTube with OptiSigns",
                    url="https://support.optisigns.com/hc/en-us/articles/360051014713",
                    body_html="<p>Use YouTube app.</p>",
                    updated_at="2026-11-25T18:07:32Z",
                )
            ],
            True,
        ),
    )

    fake_gemini = MagicMock()
    fake_gemini.ensure_store.return_value = "fileSearchStores/store-cli"
    fake_gemini.upload_document.return_value = UploadResult(
        document_name="fileSearchStores/store-cli/documents/yt-1",
        parent="fileSearchStores/store-cli",
    )
    fake_gemini.get_store_stats.return_value = StoreStats(
        store_id="fileSearchStores/store-cli",
        active_documents_count=1,
    )
    monkeypatch.setattr("optibot.main._build_gemini_service", lambda settings: fake_gemini)

    exit_code = run_cli([])
    assert exit_code == 0

    summary_txt = (tmp_path / "logs" / "last_summary.txt").read_text(encoding="utf-8")
    assert "Execution status: SUCCESS" in summary_txt
    assert "Added: 1" in summary_txt
    assert "Store ID: fileSearchStores/store-cli" in summary_txt

    summary_json = json.loads(
        (tmp_path / "logs" / "last_summary.json").read_text(encoding="utf-8")
    )
    assert summary_json["status"] == "SUCCESS"
    assert summary_json["uploaded_files"] == 1

