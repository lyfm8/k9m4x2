from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from optibot.config.settings import OPTIBOT_SYSTEM_PROMPT
from optibot.models import AskResult, StoreStats, UploadResult

logger = logging.getLogger("optibot.services.gemini")

ARTICLE_URL_PATTERN = re.compile(r"Article URL:\s*(https?://[^\s)\]>]+)", re.IGNORECASE)
GENERIC_URL_PATTERN = re.compile(r"https?://[^\s)\]>\"']+")
RETRYABLE_HTTP_CODES = {408, 429, 500, 502, 503, 504}
AUTH_HTTP_CODES = {401, 403}


class GeminiError(RuntimeError):
    """Base error for Gemini File Search operations."""


class GeminiAuthError(GeminiError):
    """Raised when the Gemini API key is invalid or unauthorized (non-retryable)."""


class GeminiQuotaError(GeminiError):
    """Raised when Gemini API rate limit or quota (429) is exhausted."""


class GeminiTimeoutError(GeminiError):
    """Raised when an upload or indexing operation exceeds the timeout."""


class GeminiUploadError(GeminiError):
    """Raised when uploading or indexing a document into a File Search Store fails."""


def _extract_status_code(exc: BaseException) -> int | None:
    current: BaseException | None = exc
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        for attr in ("code", "status_code"):
            val = getattr(current, attr, None)
            if isinstance(val, int):
                return val
            if isinstance(val, str) and val.isdigit():
                return int(val)
        msg = str(current).upper()
        if "API_KEY_INVALID" in msg or "UNAUTHENTICATED" in msg:
            return 401
        if "PERMISSION_DENIED" in msg:
            return 403
        if "RESOURCE_EXHAUSTED" in msg or "429" in msg:
            return 429
        if "NOT_FOUND" in msg or "404" in msg:
            return 404
        current = current.__cause__
    return None


def _is_transient_exception(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    code = _extract_status_code(exc)
    return code in RETRYABLE_HTTP_CODES


def _get_field(obj: Any, *names: str) -> Any:
    if obj is None:
        return None
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            val = getattr(obj, name)
            if val is not None:
                return val
    return None


class GeminiService:
    """Wrapper around Google Gen AI SDK File Search Store APIs."""

    def __init__(
        self,
        api_key: str | None = None,
        client: Any | None = None,
        chunk_max_tokens: int = 400,
        chunk_overlap_tokens: int = 50,
        poll_interval_seconds: float = 2.0,
        operation_timeout_seconds: int = 180,
        max_retries: int = 3,
        retry_backoff_base: float = 1.5,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if client is not None:
            self.client = client
        else:
            if not api_key:
                raise GeminiAuthError(
                    "Missing Gemini API key. Set API_KEY or GEMINI_API_KEY."
                )
            self.client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )

        self.chunk_max_tokens = chunk_max_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens
        self.poll_interval_seconds = poll_interval_seconds
        self.operation_timeout_seconds = operation_timeout_seconds
        self.max_retries = max_retries
        self.retry_backoff_base = retry_backoff_base
        self.sleep_fn = sleep_fn
        self.monotonic_fn = monotonic_fn

    def _call_with_retry(self, operation_name: str, fn: Callable[[], Any]) -> Any:
        for attempt in range(self.max_retries + 1):
            try:
                return fn()
            except GeminiError:
                raise
            except Exception as exc:
                code = _extract_status_code(exc)
                if code in AUTH_HTTP_CODES:
                    raise GeminiAuthError(
                        f"Authentication failed during {operation_name} (HTTP {code}): {exc}"
                    ) from exc

                if _is_transient_exception(exc) and attempt < self.max_retries:
                    delay = self.retry_backoff_base * (2**attempt)
                    logger.warning(
                        "Transient Gemini error during %s (attempt %d/%d, code=%s): %s; retrying in %.2fs",
                        operation_name,
                        attempt + 1,
                        self.max_retries + 1,
                        code,
                        exc,
                        delay,
                    )
                    self.sleep_fn(delay)
                    continue

                if code == 429:
                    raise GeminiQuotaError(
                        f"Gemini API quota/rate limit exceeded during {operation_name}: {exc}"
                    ) from exc
                if isinstance(exc, TimeoutError):
                    raise GeminiTimeoutError(
                        f"Timed out during {operation_name}: {exc}"
                    ) from exc
                raise GeminiError(f"Gemini API error during {operation_name}: {exc}") from exc

        raise GeminiError(f"Unexpected retry exhaustion during {operation_name}")

    def ensure_store(
        self,
        store_id: str | None = None,
        display_name: str = "optibot-kb",
    ) -> str:
        """Reuse an existing File Search Store or create a new one."""
        if store_id:
            store = self._call_with_retry(
                "file_search_stores.get",
                lambda: self.client.file_search_stores.get(name=store_id),
            )
            resolved_name = _get_field(store, "name") or store_id
            logger.info("Reusing Gemini File Search Store: %s", resolved_name)
            return str(resolved_name)

        store = self._call_with_retry(
            "file_search_stores.create",
            lambda: self.client.file_search_stores.create(
                config={"display_name": display_name}
            ),
        )
        created_name = _get_field(store, "name")
        if not created_name:
            raise GeminiError("Gemini API returned a File Search Store without a name")
        logger.info("Created Gemini File Search Store: %s", created_name)
        return str(created_name)

    def upload_document(
        self,
        store_id: str,
        file_path: Path,
        display_name: str,
        custom_metadata: dict[str, str] | None = None,
    ) -> UploadResult:
        """Upload a Markdown file to a File Search Store and poll until indexed."""
        config: dict[str, Any] = {
            "display_name": display_name[:512],
            "mime_type": "text/markdown",
            "chunking_config": {
                "white_space_config": {
                    "max_tokens_per_chunk": self.chunk_max_tokens,
                    "max_overlap_tokens": self.chunk_overlap_tokens,
                }
            },
        }
        if custom_metadata:
            config["custom_metadata"] = [
                {"key": key, "string_value": str(value)[:256]}
                for key, value in custom_metadata.items()
                if value is not None
            ]

        operation = self._call_with_retry(
            f"upload_to_file_search_store({display_name})",
            lambda: self.client.file_search_stores.upload_to_file_search_store(
                file_search_store_name=store_id,
                file=str(file_path),
                config=config,
            ),
        )

        deadline = self.monotonic_fn() + self.operation_timeout_seconds
        while not bool(_get_field(operation, "done")):
            if self.monotonic_fn() >= deadline:
                raise GeminiTimeoutError(
                    f"Timed out after {self.operation_timeout_seconds}s waiting for "
                    f"document indexing ({display_name})"
                )
            self.sleep_fn(self.poll_interval_seconds)
            operation = self._call_with_retry(
                f"operations.get({display_name})",
                lambda op=operation: self.client.operations.get(op),
            )

        op_error = _get_field(operation, "error")
        if op_error:
            raise GeminiUploadError(
                f"Indexing failed for {display_name}: {op_error}"
            )

        response = _get_field(operation, "response")
        doc_name = _get_field(response, "document_name", "documentName")
        parent = _get_field(response, "parent") or store_id
        size_bytes_raw = _get_field(response, "size_bytes", "sizeBytes")
        mime_type = _get_field(response, "mime_type", "mimeType") or "text/markdown"

        if not doc_name:
            raise GeminiUploadError(
                f"Upload completed without a document_name for {display_name}"
            )

        size_bytes = int(size_bytes_raw) if size_bytes_raw is not None else None
        logger.info("Indexed document %s (%s)", display_name, doc_name)

        # Gemini File Search API does not expose per-document chunk counts.
        return UploadResult(
            document_name=str(doc_name),
            parent=str(parent),
            size_bytes=size_bytes,
            mime_type=str(mime_type),
            chunks_embedded=None,
        )

    def delete_document(self, document_name: str) -> None:
        """Delete a document (and its chunks) from a File Search Store."""
        if not document_name:
            return
        try:
            self._call_with_retry(
                f"documents.delete({document_name})",
                lambda: self.client.file_search_stores.documents.delete(
                    name=document_name,
                    config={"force": True},
                ),
            )
            logger.info("Deleted previous Gemini document: %s", document_name)
        except GeminiError as exc:
            if _extract_status_code(exc) == 404:
                logger.warning(
                    "Document %s was already absent during delete; continuing",
                    document_name,
                )
                return
            raise

    def get_store_stats(self, store_id: str) -> StoreStats:
        store = self._call_with_retry(
            "file_search_stores.get(stats)",
            lambda: self.client.file_search_stores.get(name=store_id),
        )

        def _to_int(val: Any) -> int | None:
            if val is None:
                return None
            try:
                return int(val)
            except (TypeError, ValueError):
                return None

        return StoreStats(
            store_id=str(_get_field(store, "name") or store_id),
            active_documents_count=_to_int(
                _get_field(store, "active_documents_count", "activeDocumentsCount")
            ),
            pending_documents_count=_to_int(
                _get_field(store, "pending_documents_count", "pendingDocumentsCount")
            ),
            failed_documents_count=_to_int(
                _get_field(store, "failed_documents_count", "failedDocumentsCount")
            ),
            size_bytes=_to_int(_get_field(store, "size_bytes", "sizeBytes")),
        )

    def ask(
        self,
        question: str,
        store_id: str,
        model: str = "gemini-3.5-flash-lite",
    ) -> AskResult:
        """Query the File Search Store using the exact verbatim OptiBot system prompt."""
        config = types.GenerateContentConfig(
            system_instruction=OPTIBOT_SYSTEM_PROMPT,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_id],
                    )
                )
            ],
        )

        response = self._call_with_retry(
            "models.generate_content",
            lambda: self.client.models.generate_content(
                model=model,
                contents=question,
                config=config,
            ),
        )

        answer_text = str(_get_field(response, "text") or "").strip()
        raw_urls = ARTICLE_URL_PATTERN.findall(answer_text) or GENERIC_URL_PATTERN.findall(
            answer_text
        )
        cited_urls: list[str] = []
        for match in raw_urls:
            cleaned = match.rstrip(".,;:)")
            if cleaned and cleaned not in cited_urls:
                cited_urls.append(cleaned)

        grounding_sources: list[str] = []
        candidates = _get_field(response, "candidates") or []
        for candidate in candidates:
            metadata = _get_field(candidate, "grounding_metadata", "groundingMetadata")
            chunks = _get_field(metadata, "grounding_chunks", "groundingChunks") or []
            for chunk in chunks:
                ctx = _get_field(chunk, "retrieved_context", "retrievedContext")
                title = _get_field(ctx, "title", "uri")
                if title and str(title) not in grounding_sources:
                    grounding_sources.append(str(title))

        return AskResult(
            question=question,
            answer=answer_text,
            cited_urls=cited_urls,
            grounding_sources=grounding_sources,
            model=model,
            store_id=store_id,
        )
