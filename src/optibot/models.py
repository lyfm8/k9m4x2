from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class RawArticle:
    article_id: str
    title: str
    url: str
    body_html: str
    updated_at: str = ""
    draft: bool = False


@dataclass(frozen=True)
class ParsedArticle:
    article_id: str
    title: str
    slug: str
    url: str
    cleaned_html: str
    updated_at: str = ""


@dataclass(frozen=True)
class MarkdownDocument:
    article_id: str
    title: str
    slug: str
    url: str
    markdown: str
    content_hash: str
    updated_at: str = ""
    file_path: Path | None = None


@dataclass(frozen=True)
class ArticleCollectionResult:
    documents: list[MarkdownDocument]
    saved_paths: list[Path]
    total_raw: int
    skipped_reasons: list[str]
    is_complete_catalog: bool


@dataclass
class ArticleState:
    article_id: str
    url: str
    slug: str
    title: str
    content_hash: str
    gemini_document_name: str
    updated_at: str = ""
    last_synced_at: str = ""


@dataclass
class SyncState:
    version: int = 1
    store_id: str | None = None
    last_successful_sync_at: str | None = None
    articles: dict[str, ArticleState] = field(default_factory=dict)


@dataclass(frozen=True)
class UploadResult:
    document_name: str
    parent: str
    size_bytes: int | None = None
    mime_type: str | None = None
    chunks_embedded: int | None = None


@dataclass(frozen=True)
class StoreStats:
    store_id: str
    active_documents_count: int | None = None
    pending_documents_count: int | None = None
    failed_documents_count: int | None = None
    size_bytes: int | None = None


@dataclass
class SyncSummary:
    status: str
    total_scanned: int
    added: int
    updated: int
    skipped: int
    deleted: int
    failed: int
    uploaded_files: int
    store_id: str | None
    duration_seconds: float
    completed_at: str
    chunks_embedded_note: str = "Not reported by Gemini File Search API"
    active_documents_in_store: int | None = None
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AskResult:
    question: str
    answer: str
    cited_urls: list[str]
    grounding_sources: list[str]
    model: str
    store_id: str
