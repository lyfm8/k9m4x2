from __future__ import annotations

import logging
from dataclasses import replace

from optibot.models import ArticleCollectionResult, MarkdownDocument
from optibot.scraper.article_parser import parse_and_deduplicate_articles
from optibot.scraper.client import ZendeskClient
from optibot.scraper.markdown_converter import convert_article_to_markdown
from optibot.storage.file_repository import FileRepository

logger = logging.getLogger("optibot.services.article")


class ArticleService:
    """Coordinate scraping, cleaning, deduplicating, Markdown conversion, and saving."""

    def __init__(
        self,
        client: ZendeskClient,
        file_repository: FileRepository,
        base_url: str = "https://support.optisigns.com",
    ) -> None:
        self.client = client
        self.file_repository = file_repository
        self.base_url = base_url.rstrip("/")

    def collect_articles(self, max_articles: int = 0) -> ArticleCollectionResult:
        raw_articles, is_complete = self.client.fetch_articles(max_articles=max_articles)
        parsed, skipped_reasons = parse_and_deduplicate_articles(
            raw_articles, base_url=self.base_url
        )

        documents: list[MarkdownDocument] = [
            convert_article_to_markdown(article) for article in parsed
        ]
        saved_paths = self.file_repository.save_documents(documents)

        documents_with_paths = [
            replace(doc, file_path=path)
            for doc, path in zip(documents, saved_paths, strict=True)
        ]

        logger.info(
            "Collected %d valid Markdown articles (raw=%d, skipped=%d, complete_catalog=%s)",
            len(documents_with_paths),
            len(raw_articles),
            len(skipped_reasons),
            is_complete,
        )
        return ArticleCollectionResult(
            documents=documents_with_paths,
            saved_paths=saved_paths,
            total_raw=len(raw_articles),
            skipped_reasons=skipped_reasons,
            is_complete_catalog=is_complete,
        )
