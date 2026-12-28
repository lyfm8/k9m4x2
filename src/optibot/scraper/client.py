from __future__ import annotations

import logging
import time
from collections.abc import Callable

import requests

from optibot.models import RawArticle

logger = logging.getLogger("optibot.scraper.client")

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ScraperError(RuntimeError):
    """Base error raised when scraping support articles fails."""


class ScraperAuthError(ScraperError):
    """Raised on non-retryable authentication or authorization errors."""


class ZendeskClient:
    """Fetch help-center articles from Zendesk Help Center API v2."""

    def __init__(
        self,
        base_url: str = "https://support.optisigns.com",
        locale: str = "en-us",
        per_page: int = 100,
        timeout_seconds: int = 30,
        max_retries: int = 3,
        backoff_base: float = 1.5,
        session: requests.Session | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.locale = locale
        self.per_page = per_page
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.session = session or requests.Session()
        self.sleep_fn = sleep_fn

    def _get_json(self, url: str) -> dict:
        headers = {
            "Accept": "application/json",
            "User-Agent": "OptiBot-KnowledgeSync/1.0",
        }
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = self.session.get(
                    url,
                    headers=headers,
                    timeout=self.timeout_seconds,
                )
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    raise ScraperError(
                        f"Network error fetching {url} after {attempt + 1} attempts: {exc}"
                    ) from exc
                delay = self.backoff_base * (2**attempt)
                logger.warning(
                    "Transient network error on %s (attempt %d/%d): %s; retrying in %.2fs",
                    url,
                    attempt + 1,
                    self.max_retries + 1,
                    exc,
                    delay,
                )
                self.sleep_fn(delay)
                continue

            status = response.status_code
            if status == 200:
                try:
                    return response.json()
                except ValueError as exc:
                    raise ScraperError(f"Invalid JSON payload from {url}") from exc

            if status in (401, 403):
                raise ScraperAuthError(
                    f"Authentication/authorization error ({status}) fetching {url}"
                )

            if status in RETRYABLE_STATUS_CODES:
                last_error = ScraperError(f"HTTP {status} fetching {url}")
                if attempt >= self.max_retries:
                    raise last_error
                retry_after = response.headers.get("Retry-After") if hasattr(response, "headers") and isinstance(response.headers, dict) else None
                delay = self.backoff_base * (2**attempt)
                if retry_after and str(retry_after).isdigit():
                    delay = max(delay, float(retry_after))
                logger.warning(
                    "HTTP %d on %s (attempt %d/%d); retrying in %.2fs",
                    status,
                    url,
                    attempt + 1,
                    self.max_retries + 1,
                    delay,
                )
                self.sleep_fn(delay)
                continue

            raise ScraperError(f"Non-retryable HTTP {status} fetching {url}")

        raise ScraperError(f"Failed fetching {url}: {last_error}")

    def fetch_articles(self, max_articles: int = 0) -> tuple[list[RawArticle], bool]:
        """Fetch articles across Zendesk pagination.

        Returns (articles, is_complete_catalog).
        """
        next_url: str | None = (
            f"{self.base_url}/api/v2/help_center/{self.locale}/articles.json"
            f"?per_page={self.per_page}&sort_by=updated_at&sort_order=desc"
        )
        articles: list[RawArticle] = []
        page_num = 0
        reached_end = False

        while next_url:
            page_num += 1
            payload = self._get_json(next_url)
            raw_items = payload.get("articles") or []
            logger.info("Fetched Zendesk page %d (%d items)", page_num, len(raw_items))

            for item in raw_items:
                articles.append(
                    RawArticle(
                        article_id=str(item.get("id", "")),
                        title=str(item.get("title") or ""),
                        url=str(item.get("html_url") or ""),
                        body_html=str(item.get("body") or ""),
                        updated_at=str(item.get("updated_at") or ""),
                        draft=bool(item.get("draft", False)),
                    )
                )
                if max_articles > 0 and len(articles) >= max_articles:
                    next_url = None
                    break
            else:
                next_url = payload.get("next_page")
                if not next_url:
                    reached_end = True

        return articles, reached_end
