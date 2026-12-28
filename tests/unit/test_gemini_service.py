from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from optibot.config.settings import OPTIBOT_SYSTEM_PROMPT
from optibot.services.gemini_service import (
    GeminiAuthError,
    GeminiService,
    GeminiTimeoutError,
    GeminiUploadError,
)


class FakeAPIError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.status = str(code)
        self.message = message


def _make_mock_client() -> MagicMock:
    client = MagicMock()
    client.file_search_stores = MagicMock()
    client.file_search_stores.documents = MagicMock()
    client.operations = MagicMock()
    client.models = MagicMock()
    return client


def test_ensure_store_reuses_existing_store() -> None:
    client = _make_mock_client()
    client.file_search_stores.get.return_value = SimpleNamespace(
        name="fileSearchStores/existing-123",
        display_name="optibot-kb",
    )

    service = GeminiService(client=client, sleep_fn=lambda _: None)
    store_id = service.ensure_store(
        store_id="fileSearchStores/existing-123", display_name="optibot-kb"
    )

    assert store_id == "fileSearchStores/existing-123"
    client.file_search_stores.get.assert_called_once_with(
        name="fileSearchStores/existing-123"
    )
    client.file_search_stores.create.assert_not_called()


def test_ensure_store_creates_store_when_none_provided() -> None:
    client = _make_mock_client()
    client.file_search_stores.create.return_value = SimpleNamespace(
        name="fileSearchStores/new-store-456",
        display_name="optibot-kb",
    )

    service = GeminiService(client=client, sleep_fn=lambda _: None)
    store_id = service.ensure_store(store_id=None, display_name="optibot-kb")

    assert store_id == "fileSearchStores/new-store-456"
    client.file_search_stores.create.assert_called_once()


def test_upload_document_uses_chunking_config_and_polls_until_done(
    tmp_path: Path,
) -> None:
    md_file = tmp_path / "youtube.md"
    md_file.write_text("# YouTube\n\nArticle URL: https://support.optisigns.com/1\n", encoding="utf-8")

    client = _make_mock_client()
    pending_op = SimpleNamespace(name="operations/op-1", done=False, error=None, response=None)
    done_op = SimpleNamespace(
        name="operations/op-1",
        done=True,
        error=None,
        response=SimpleNamespace(
            parent="fileSearchStores/store-1",
            document_name="fileSearchStores/store-1/documents/youtube-abc",
        ),
    )
    client.file_search_stores.upload_to_file_search_store.return_value = pending_op
    client.operations.get.return_value = done_op

    sleeps: list[float] = []
    service = GeminiService(
        client=client,
        chunk_max_tokens=400,
        chunk_overlap_tokens=50,
        poll_interval_seconds=0.1,
        sleep_fn=sleeps.append,
    )

    result = service.upload_document(
        store_id="fileSearchStores/store-1",
        file_path=md_file,
        display_name="how-to-use-youtube",
        custom_metadata={"article_id": "360051014713", "source_url": "https://support.optisigns.com/1"},
    )

    assert result.document_name == "fileSearchStores/store-1/documents/youtube-abc"
    assert result.parent == "fileSearchStores/store-1"
    assert result.chunks_embedded is None
    assert len(sleeps) == 1

    call_kwargs = client.file_search_stores.upload_to_file_search_store.call_args.kwargs
    assert call_kwargs["file_search_store_name"] == "fileSearchStores/store-1"
    config = call_kwargs["config"]
    assert config["display_name"] == "how-to-use-youtube"
    assert config["mime_type"] == "text/markdown"
    assert config["chunking_config"]["white_space_config"]["max_tokens_per_chunk"] == 400
    assert config["chunking_config"]["white_space_config"]["max_overlap_tokens"] == 50


def test_upload_document_retries_on_429_and_succeeds(tmp_path: Path) -> None:
    md_file = tmp_path / "doc.md"
    md_file.write_text("# Doc\n", encoding="utf-8")

    client = _make_mock_client()
    done_op = SimpleNamespace(
        name="operations/op-2",
        done=True,
        error=None,
        response=SimpleNamespace(
            parent="fileSearchStores/store-1",
            document_name="fileSearchStores/store-1/documents/doc-1",
        ),
    )
    client.file_search_stores.upload_to_file_search_store.side_effect = [
        FakeAPIError(429, "RESOURCE_EXHAUSTED"),
        done_op,
    ]

    sleeps: list[float] = []
    service = GeminiService(
        client=client,
        max_retries=3,
        retry_backoff_base=0.2,
        sleep_fn=sleeps.append,
    )

    result = service.upload_document(
        store_id="fileSearchStores/store-1",
        file_path=md_file,
        display_name="doc",
    )
    assert result.document_name == "fileSearchStores/store-1/documents/doc-1"
    assert client.file_search_stores.upload_to_file_search_store.call_count == 2
    assert len(sleeps) == 1


def test_upload_document_does_not_retry_on_401_auth_error(tmp_path: Path) -> None:
    md_file = tmp_path / "doc.md"
    md_file.write_text("# Doc\n", encoding="utf-8")

    client = _make_mock_client()
    client.file_search_stores.upload_to_file_search_store.side_effect = FakeAPIError(
        401, "API_KEY_INVALID"
    )

    sleeps: list[float] = []
    service = GeminiService(client=client, max_retries=3, sleep_fn=sleeps.append)

    with pytest.raises(GeminiAuthError):
        service.upload_document(
            store_id="fileSearchStores/store-1",
            file_path=md_file,
            display_name="doc",
        )

    assert client.file_search_stores.upload_to_file_search_store.call_count == 1
    assert sleeps == []


def test_upload_document_raises_on_operation_error_and_timeout(tmp_path: Path) -> None:
    md_file = tmp_path / "doc.md"
    md_file.write_text("# Doc\n", encoding="utf-8")

    client = _make_mock_client()
    client.file_search_stores.upload_to_file_search_store.return_value = SimpleNamespace(
        name="operations/fail",
        done=True,
        error={"code": 3, "message": "Invalid markdown"},
        response=None,
    )
    service = GeminiService(client=client, sleep_fn=lambda _: None)
    with pytest.raises(GeminiUploadError):
        service.upload_document("fileSearchStores/s", md_file, "doc")

    # Timeout case
    never_done = SimpleNamespace(name="operations/slow", done=False, error=None, response=None)
    client.file_search_stores.upload_to_file_search_store.return_value = never_done
    client.operations.get.return_value = never_done

    ticks = iter([0.0, 1.0, 5.0])
    service_timeout = GeminiService(
        client=client,
        operation_timeout_seconds=2,
        poll_interval_seconds=0.1,
        sleep_fn=lambda _: None,
        monotonic_fn=lambda: next(ticks),
    )
    with pytest.raises(GeminiTimeoutError):
        service_timeout.upload_document("fileSearchStores/s", md_file, "doc")


def test_ask_passes_verbatim_system_prompt_and_extracts_citations() -> None:
    client = _make_mock_client()
    chunk = SimpleNamespace(
        retrieved_context=SimpleNamespace(
            title="how-to-use-youtube-with-optisigns",
            uri=None,
        )
    )
    candidate = SimpleNamespace(
        grounding_metadata=SimpleNamespace(grounding_chunks=[chunk])
    )
    client.models.generate_content.return_value = SimpleNamespace(
        text=(
            "• Open Files/Assets in OptiSigns.\n"
            "• Click Apps and select YouTube.\n"
            "Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns"
        ),
        candidates=[candidate],
    )

    service = GeminiService(client=client, sleep_fn=lambda _: None)
    res = service.ask(
        question="How do I add a YouTube video?",
        store_id="fileSearchStores/store-1",
        model="gemini-2.5-flash-lite",
    )

    assert res.cited_urls == [
        "https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns"
    ]
    assert res.grounding_sources == ["how-to-use-youtube-with-optisigns"]

    kwargs = client.models.generate_content.call_args.kwargs
    assert kwargs["model"] == "gemini-2.5-flash-lite"
    assert kwargs["config"].system_instruction == OPTIBOT_SYSTEM_PROMPT
    assert kwargs["config"].tools[0].file_search.file_search_store_names == [
        "fileSearchStores/store-1"
    ]


def test_gemini_service_initializes_client_with_v1beta_api_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return _make_mock_client()

    monkeypatch.setattr("optibot.services.gemini_service.genai.Client", fake_client)
    GeminiService(api_key="dummy-key")
    assert captured["api_key"] == "dummy-key"
    assert captured["http_options"].api_version == "v1beta"


def test_ask_extracts_markdown_linked_citation_urls_when_article_url_prefix_omitted() -> None:
    client = _make_mock_client()
    client.models.generate_content.return_value = SimpleNamespace(
        text=(
            "* Open Files/Assets > Apps > YouTube.\n"
            "See [How to Use YouTube with OptiSigns]"
            "(https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns)."
        ),
        candidates=[],
    )

    service = GeminiService(client=client, sleep_fn=lambda _: None)
    res = service.ask(
        question="How do I add a YouTube video?",
        store_id="fileSearchStores/store-1",
        model="gemini-3.5-flash-lite",
    )
    assert res.cited_urls == [
        "https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns"
    ]
