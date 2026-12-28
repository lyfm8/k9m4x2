from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from optibot.scraper.client import ScraperAuthError, ScraperError, ZendeskClient
from optibot.services.article_service import ArticleService
from optibot.storage.file_repository import FileRepository


def _make_response(status_code: int, payload: dict | None = None) -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.json.return_value = payload or {}
    resp.text = str(payload or "")
    return resp


def test_zendesk_client_paginates_and_retries_transient_429() -> None:
    session = MagicMock(spec=requests.Session)
    page1 = {
        "articles": [
            {
                "id": 101,
                "title": "Article One",
                "html_url": "https://support.optisigns.com/hc/en-us/articles/101-one",
                "body": "<p>First article body</p>",
                "updated_at": "2026-12-01T00:00:00Z",
                "draft": False,
            }
        ],
        "next_page": "https://support.optisigns.com/api/v2/help_center/en-us/articles.json?page=2",
    }
    page2 = {
        "articles": [
            {
                "id": 102,
                "title": "Article Two",
                "html_url": "https://support.optisigns.com/hc/en-us/articles/102-two",
                "body": "<p>Second article body</p>",
                "updated_at": "2026-12-02T00:00:00Z",
                "draft": False,
            }
        ],
        "next_page": None,
    }
    session.get.side_effect = [
        _make_response(429, {"error": "rate limited"}),
        _make_response(200, page1),
        _make_response(200, page2),
    ]

    sleeps: list[float] = []
    client = ZendeskClient(
        base_url="https://support.optisigns.com",
        session=session,
        max_retries=3,
        backoff_base=0.1,
        sleep_fn=sleeps.append,
    )

    articles, complete = client.fetch_articles()
    assert complete is True
    assert len(articles) == 2
    assert [a.article_id for a in articles] == ["101", "102"]
    assert len(sleeps) == 1


def test_zendesk_client_does_not_retry_auth_failure() -> None:
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _make_response(401, {"error": "unauthorized"})

    sleeps: list[float] = []
    client = ZendeskClient(
        base_url="https://support.optisigns.com",
        session=session,
        max_retries=3,
        sleep_fn=sleeps.append,
    )

    with pytest.raises(ScraperAuthError):
        client.fetch_articles()

    assert session.get.call_count == 1
    assert sleeps == []


def test_zendesk_client_retries_timeout_and_raises_after_exhaustion() -> None:
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = requests.Timeout("timed out")

    sleeps: list[float] = []
    client = ZendeskClient(
        base_url="https://support.optisigns.com",
        session=session,
        max_retries=2,
        backoff_base=0.05,
        sleep_fn=sleeps.append,
    )

    with pytest.raises(ScraperError):
        client.fetch_articles()

    assert session.get.call_count == 3
    assert len(sleeps) == 2


def test_article_service_collects_cleans_converts_and_saves(tmp_path: Path) -> None:
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _make_response(
        200,
        {
            "articles": [
                {
                    "id": 360051014713,
                    "title": "How to Use YouTube with OptiSigns",
                    "html_url": "https://support.optisigns.com/hc/en-us/articles/360051014713-yt",
                    "body": "<h2>Steps</h2><p>Go to <a href='/hc/en-us/articles/1'>Portal</a>.</p>",
                    "updated_at": "2026-11-25T18:07:32Z",
                    "draft": False,
                },
                {
                    "id": 999,
                    "title": "Broken Empty",
                    "html_url": "https://support.optisigns.com/hc/en-us/articles/999-empty",
                    "body": "",
                    "updated_at": "2026-11-25T18:07:32Z",
                    "draft": False,
                },
            ],
            "next_page": None,
        },
    )

    client = ZendeskClient(base_url="https://support.optisigns.com", session=session)
    file_repo = FileRepository(tmp_path / "articles")
    service = ArticleService(
        client=client,
        file_repository=file_repo,
        base_url="https://support.optisigns.com",
    )

    result = service.collect_articles()
    assert result.is_complete_catalog is True
    assert result.total_raw == 2
    assert len(result.documents) == 1
    assert len(result.skipped_reasons) == 1
    assert len(result.saved_paths) == 1

    saved_text = result.saved_paths[0].read_text(encoding="utf-8")
    assert "https://support.optisigns.com/hc/en-us/articles/1" in saved_text
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-yt" in saved_text
