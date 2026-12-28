from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from optibot.config.settings import Settings, load_settings
from optibot.scraper.client import ScraperError, ZendeskClient
from optibot.services.article_service import ArticleService
from optibot.services.gemini_service import GeminiError, GeminiService
from optibot.services.sync_service import SyncService, format_summary
from optibot.storage.file_repository import FileRepository
from optibot.storage.state_repository import StateCorruptionError, StateRepository
from optibot.utils.logging_config import configure_logging


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="OptiBot knowledge base scraper, incremental Gemini uploader, and QA CLI."
    )
    parser.add_argument(
        "--scrape-only",
        action="store_true",
        help="Only scrape support articles and convert them to Markdown (no Gemini API calls).",
    )
    parser.add_argument(
        "--ask",
        type=str,
        default=None,
        help="Ask OptiBot a single question against the configured Gemini File Search Store.",
    )
    parser.add_argument(
        "--sanity-check",
        action="store_true",
        help="Run mandatory YouTube + out-of-scope sanity checks and write logs/sanity_check.json.",
    )
    parser.add_argument(
        "--max-articles",
        type=int,
        default=None,
        help="Override MAX_ARTICLES (0 = all published articles).",
    )
    return parser


def _build_gemini_service(settings: Settings) -> GeminiService:
    return GeminiService(
        api_key=settings.api_key,
        chunk_max_tokens=settings.chunk_max_tokens,
        chunk_overlap_tokens=settings.chunk_overlap_tokens,
        poll_interval_seconds=settings.poll_interval_seconds,
        operation_timeout_seconds=settings.operation_timeout_seconds,
        max_retries=settings.max_retries,
        retry_backoff_base=settings.retry_backoff_base,
    )


def _resolve_store_id(settings: Settings, state_repo: StateRepository) -> str:
    if settings.gemini_store_id:
        return settings.gemini_store_id
    state = state_repo.load()
    if state.store_id:
        return state.store_id
    raise RuntimeError(
        "No Gemini File Search Store ID found. Run the sync job first or set GEMINI_STORE_ID."
    )


def run_cli(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    settings = load_settings()
    logger, log_file = configure_logging(
        settings.log_dir,
        secrets=[settings.api_key] if settings.api_key else [],
    )
    max_articles = (
        args.max_articles if args.max_articles is not None else settings.max_articles
    )

    try:
        if args.scrape_only:
            client = ZendeskClient(
                base_url=settings.zendesk_base_url,
                timeout_seconds=settings.request_timeout_seconds,
                max_retries=settings.max_retries,
                backoff_base=settings.retry_backoff_base,
            )
            file_repo = FileRepository(settings.data_dir)
            article_service = ArticleService(
                client=client,
                file_repository=file_repo,
                base_url=settings.zendesk_base_url,
            )
            result = article_service.collect_articles(max_articles=max_articles)
            logger.info(
                "Scrape completed: %d valid Markdown files saved to %s (log=%s)",
                len(result.documents),
                settings.data_dir,
                log_file,
            )
            return 0 if result.documents else 1

        state_repo = StateRepository(settings.state_file)

        if args.ask or args.sanity_check:
            gemini_service = _build_gemini_service(settings)
            store_id = _resolve_store_id(settings, state_repo)

            if args.ask:
                res = gemini_service.ask(
                    question=args.ask,
                    store_id=store_id,
                    model=settings.gemini_model,
                )
                print(res.answer)
                return 0

            questions = [
                "How do I add a YouTube video?",
                "What is the private Wi-Fi password for OptiSigns headquarters?",
            ]
            results = [
                asdict(
                    gemini_service.ask(
                        question=q,
                        store_id=store_id,
                        model=settings.gemini_model,
                    )
                )
                for q in questions
            ]
            output_path = settings.log_dir / "sanity_check.json"
            output_path.write_text(
                json.dumps(results, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            for item in results:
                print(f"\nQ: {item['question']}\nA:\n{item['answer']}\nCited URLs: {item['cited_urls']}")
            logger.info("Saved sanity check report to %s", output_path)
            return 0

        # Default mode: full incremental daily sync job.
        client = ZendeskClient(
            base_url=settings.zendesk_base_url,
            timeout_seconds=settings.request_timeout_seconds,
            max_retries=settings.max_retries,
            backoff_base=settings.retry_backoff_base,
        )
        file_repo = FileRepository(settings.data_dir)
        article_service = ArticleService(
            client=client,
            file_repository=file_repo,
            base_url=settings.zendesk_base_url,
        )
        gemini_service = _build_gemini_service(settings)
        sync_service = SyncService(
            article_service=article_service,
            gemini_service=gemini_service,
            state_repository=state_repo,
            store_display_name=settings.gemini_store_display_name,
            upload_workers=settings.upload_workers,
        )

        summary = sync_service.run(
            max_articles=max_articles,
            configured_store_id=settings.gemini_store_id,
        )
        rendered = format_summary(summary)
        logger.info("\n%s", rendered)

        (settings.log_dir / "last_summary.txt").write_text(
            rendered + "\n", encoding="utf-8"
        )
        (settings.log_dir / "last_summary.json").write_text(
            json.dumps(asdict(summary), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return 0 if summary.status == "SUCCESS" else 1

    except (ScraperError, GeminiError, StateCorruptionError, RuntimeError, OSError) as exc:
        logger.error("OptiBot job failed: %s", exc)
        return 1


def main() -> None:
    sys.exit(run_cli())


if __name__ == "__main__":
    main()
