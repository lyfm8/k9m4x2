from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import threading
import time
from datetime import datetime, timezone

from optibot.models import ArticleState, MarkdownDocument, SyncSummary
from optibot.services.article_service import ArticleService
from optibot.services.gemini_service import (
    GeminiAuthError,
    GeminiError,
    GeminiQuotaError,
    GeminiService,
)
from optibot.storage.state_repository import StateRepository

logger = logging.getLogger("optibot.services.sync")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_summary(summary: SyncSummary) -> str:
    lines = [
        "================================",
        "OPTIBOT DAILY JOB SUMMARY",
        "================================",
        f"Execution status: {summary.status}",
        "",
        f"Total articles scanned: {summary.total_scanned}",
        f"Added: {summary.added}",
        f"Updated: {summary.updated}",
        f"Skipped: {summary.skipped}",
        f"Deleted: {summary.deleted}",
        f"Failed: {summary.failed}",
        "",
        f"Uploaded files: {summary.uploaded_files}",
        f"Chunks embedded: {summary.chunks_embedded_note}",
        f"Store ID: {summary.store_id or 'N/A'}",
    ]
    if summary.active_documents_in_store is not None:
        lines.append(f"Active documents in store: {summary.active_documents_in_store}")
    lines.extend(
        [
            f"Duration: {summary.duration_seconds:.2f}s",
            "",
            f"Completed at: {summary.completed_at}",
            "================================",
        ]
    )
    return "\n".join(lines)


class SyncService:
    """Coordinate scraping, hash-based delta detection, safe Gemini uploads, and state updates."""

    def __init__(
        self,
        article_service: ArticleService,
        gemini_service: GeminiService,
        state_repository: StateRepository,
        store_display_name: str = "optibot-kb",
        upload_workers: int = 1,
    ) -> None:
        self.article_service = article_service
        self.gemini_service = gemini_service
        self.state_repository = state_repository
        self.store_display_name = store_display_name
        self.upload_workers = max(1, upload_workers)

    def run(
        self,
        max_articles: int = 0,
        configured_store_id: str | None = None,
    ) -> SyncSummary:
        started = time.monotonic()
        state = self.state_repository.load()

        collection = self.article_service.collect_articles(max_articles=max_articles)
        target_store_id = configured_store_id or state.store_id
        store_id = self.gemini_service.ensure_store(
            store_id=target_store_id,
            display_name=self.store_display_name,
        )
        if state.store_id != store_id:
            state.store_id = store_id
            self.state_repository.save(state)

        added = 0
        updated = 0
        skipped = 0
        deleted = 0
        failed = 0
        uploaded_files = 0
        errors: list[str] = []

        current_urls: set[str] = set()
        pending_work: list[tuple[MarkdownDocument, ArticleState | None]] = []

        for doc in collection.documents:
            current_urls.add(doc.url)
            existing = state.articles.get(doc.url)
            if existing is not None and existing.content_hash == doc.content_hash:
                skipped += 1
                continue
            pending_work.append((doc, existing))

        lock = threading.Lock()
        quota_exhausted = threading.Event()
        fatal_error: list[BaseException] = []

        def _process_one(doc: MarkdownDocument, existing: ArticleState | None) -> None:
            nonlocal added, updated, failed, uploaded_files

            if fatal_error:
                return
            if quota_exhausted.is_set():
                with lock:
                    failed += 1
                    errors.append(
                        f"Deferred {doc.slug} after Gemini API quota exhaustion"
                    )
                return

            if doc.file_path is None:
                with lock:
                    failed += 1
                    errors.append(f"Missing saved file path for {doc.slug}")
                return

            is_update = existing is not None
            try:
                upload_result = self.gemini_service.upload_document(
                    store_id=store_id,
                    file_path=doc.file_path,
                    display_name=doc.slug,
                    custom_metadata={
                        "article_id": doc.article_id,
                        "source_url": doc.url,
                        "slug": doc.slug,
                    },
                )
            except GeminiAuthError as exc:
                with lock:
                    if not fatal_error:
                        fatal_error.append(exc)
                return
            except GeminiQuotaError as exc:
                quota_exhausted.set()
                with lock:
                    failed += 1
                    msg = f"Quota exhausted uploading {doc.slug}: {exc}"
                    errors.append(msg)
                logger.error(msg)
                return
            except GeminiError as exc:
                with lock:
                    failed += 1
                    msg = f"Failed uploading {doc.slug}: {exc}"
                    errors.append(msg)
                logger.error(msg)
                return

            # Replace safely: delete the old document ONLY after the new version is active.
            if is_update and existing is not None:
                old_doc_name = existing.gemini_document_name
                if old_doc_name and old_doc_name != upload_result.document_name:
                    try:
                        self.gemini_service.delete_document(old_doc_name)
                    except GeminiError as exc:
                        logger.warning(
                            "Uploaded new version %s for %s, but failed deleting old doc %s: %s",
                            upload_result.document_name,
                            doc.slug,
                            old_doc_name,
                            exc,
                        )

            with lock:
                uploaded_files += 1
                if is_update:
                    updated += 1
                else:
                    added += 1

                state.articles[doc.url] = ArticleState(
                    article_id=doc.article_id,
                    url=doc.url,
                    slug=doc.slug,
                    title=doc.title,
                    content_hash=doc.content_hash,
                    gemini_document_name=upload_result.document_name,
                    updated_at=doc.updated_at,
                    last_synced_at=_utc_now_iso(),
                )
                try:
                    # Checkpoint immediately after each confirmed upload so partial progress survives retries.
                    self.state_repository.save(state)
                except OSError as exc:
                    if not fatal_error:
                        fatal_error.append(exc)

        if self.upload_workers == 1 or len(pending_work) <= 1:
            for doc, existing in pending_work:
                _process_one(doc, existing)
                if fatal_error:
                    raise fatal_error[0]
        else:
            with ThreadPoolExecutor(max_workers=self.upload_workers) as executor:
                futures = [
                    executor.submit(_process_one, doc, existing)
                    for doc, existing in pending_work
                ]
                for future in as_completed(futures):
                    future.result()
            if fatal_error:
                raise fatal_error[0]

        # Delete removed articles ONLY when a complete catalog scan succeeded with zero upload errors.
        if collection.is_complete_catalog and collection.documents and failed == 0:
            stale_urls = [url for url in list(state.articles.keys()) if url not in current_urls]
            if stale_urls:
                if len(state.articles) >= 10 and len(stale_urls) > len(state.articles) * 0.5:
                    logger.warning(
                        "Skipping bulk deletion of %d/%d articles as a safety guard",
                        len(stale_urls),
                        len(state.articles),
                    )
                else:
                    for stale_url in stale_urls:
                        stale_entry = state.articles[stale_url]
                        try:
                            self.gemini_service.delete_document(
                                stale_entry.gemini_document_name
                            )
                            del state.articles[stale_url]
                            deleted += 1
                        except GeminiError as exc:
                            failed += 1
                            msg = f"Failed deleting removed article {stale_url}: {exc}"
                            errors.append(msg)
                            logger.error(msg)
                    self.state_repository.save(state)

        active_docs: int | None = None
        try:
            stats = self.gemini_service.get_store_stats(store_id)
            active_docs = stats.active_documents_count
        except GeminiError as exc:
            logger.warning("Could not fetch store stats for %s: %s", store_id, exc)

        completed_at = _utc_now_iso()
        if failed == 0:
            state.last_successful_sync_at = completed_at
            self.state_repository.save(state)

        duration = time.monotonic() - started
        status = "SUCCESS" if failed == 0 else "FAILED"

        return SyncSummary(
            status=status,
            total_scanned=len(collection.documents),
            added=added,
            updated=updated,
            skipped=skipped,
            deleted=deleted,
            failed=failed,
            uploaded_files=uploaded_files,
            store_id=store_id,
            duration_seconds=duration,
            completed_at=completed_at,
            active_documents_in_store=active_docs,
            errors=errors,
        )
