from __future__ import annotations

import logging
import re
import unicodedata
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

from optibot.models import ParsedArticle, RawArticle

logger = logging.getLogger("optibot.scraper.parser")

UNWANTED_TAGS = {
    "nav",
    "header",
    "footer",
    "aside",
    "script",
    "style",
    "noscript",
    "iframe",
    "form",
    "button",
    "svg",
}

NOISE_ATTR_PATTERN = re.compile(
    r"(?:^|[-_])(cookie|consent|sidebar|advert|ads|ad|promo|breadcrumb|share-buttons|navigation|navbar|footer|header)(?:$|[-_])",
    re.IGNORECASE,
)


def generate_slug(
    title: str,
    url: str | None = None,
    article_id: str | None = None,
) -> str:
    """Create a filesystem-safe, URL-friendly slug from an article title."""
    normalized = unicodedata.normalize("NFKD", title or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    ascii_text = ascii_text.replace("'", "").replace("\u2019", "")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)[:80].strip("-")

    if slug:
        return slug
    if article_id:
        return f"article-{article_id}"
    if url:
        tail = urlsplit(url).path.rstrip("/").split("/")[-1]
        fallback = re.sub(r"[^a-z0-9]+", "-", tail.lower()).strip("-")[:80]
        if fallback:
            return fallback
    return "article"


def normalize_url(url: str, base_url: str) -> str:
    """Resolve relative links against base_url while preserving anchors and valid schemes."""
    raw = (url or "").strip()
    if not raw:
        return ""
    if raw.startswith(("#", "mailto:", "tel:")):
        return raw
    if raw.lower().startswith("javascript:"):
        return ""
    if raw.startswith("//"):
        base_scheme = urlsplit(base_url).scheme or "https"
        return f"{base_scheme}:{raw}"
    return urljoin(base_url.rstrip("/") + "/", raw)


def canonicalize_article_url(url: str) -> str:
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((scheme, netloc, path, "", ""))


def _is_noise_element(tag: Tag) -> bool:
    attrs_to_check: list[str] = []
    tag_id = tag.get("id")
    if isinstance(tag_id, str):
        attrs_to_check.append(tag_id)
    classes = tag.get("class")
    if isinstance(classes, list):
        attrs_to_check.extend(str(c) for c in classes)
    elif isinstance(classes, str):
        attrs_to_check.append(classes)

    return any(NOISE_ATTR_PATTERN.search(val) for val in attrs_to_check)


def clean_article_html(html: str, base_url: str) -> str:
    """Remove non-article chrome and normalize links and image sources."""
    if not html or not html.strip():
        return ""

    soup = BeautifulSoup(html, "html.parser")

    for tag_name in UNWANTED_TAGS:
        for el in soup.find_all(tag_name):
            el.decompose()

    # Collect first to avoid mutating the tree while iterating.
    noise_tags = [tag for tag in soup.find_all(True) if _is_noise_element(tag)]
    for tag in noise_tags:
        if tag.parent is not None:
            tag.decompose()

    for link in soup.find_all("a"):
        href = link.get("href")
        if isinstance(href, str) and href.strip():
            resolved = normalize_url(href, base_url)
            if resolved:
                link["href"] = resolved
            else:
                del link["href"]

    for img in soup.find_all("img"):
        src = img.get("src")
        if isinstance(src, str) and src.strip():
            resolved = normalize_url(src, base_url)
            if resolved:
                img["src"] = resolved
            else:
                img.decompose()
        else:
            img.decompose()

    return str(soup).strip()


def parse_and_deduplicate_articles(
    raw_articles: list[RawArticle],
    base_url: str,
) -> tuple[list[ParsedArticle], list[str]]:
    """Validate, clean, and deduplicate raw scraped articles."""
    parsed: list[ParsedArticle] = []
    skipped_reasons: list[str] = []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()

    for item in raw_articles:
        article_id = str(item.article_id or "").strip()
        title = " ".join((item.title or "").split())
        raw_url = normalize_url(item.url or "", base_url)

        if item.draft:
            skipped_reasons.append(f"Skipped draft article id={article_id}")
            continue
        if not title:
            skipped_reasons.append(f"Skipped article with missing title id={article_id}")
            continue
        if not raw_url or not raw_url.startswith(("http://", "https://")):
            skipped_reasons.append(f"Skipped article with invalid URL id={article_id}")
            continue

        canonical_url = canonicalize_article_url(raw_url)
        if article_id and article_id in seen_ids:
            skipped_reasons.append(f"Skipped duplicate article ID id={article_id}")
            continue
        if canonical_url in seen_urls:
            skipped_reasons.append(f"Skipped duplicate article URL url={raw_url}")
            continue

        cleaned_html = clean_article_html(item.body_html, base_url)
        plain_text = BeautifulSoup(cleaned_html, "html.parser").get_text(" ", strip=True)
        if not plain_text:
            skipped_reasons.append(
                f"Skipped empty article body id={article_id} title={title!r}"
            )
            continue

        if article_id:
            seen_ids.add(article_id)
        seen_urls.add(canonical_url)

        slug = generate_slug(title=title, url=raw_url, article_id=article_id)
        parsed.append(
            ParsedArticle(
                article_id=article_id,
                title=title,
                slug=slug,
                url=raw_url,
                cleaned_html=cleaned_html,
                updated_at=item.updated_at or "",
            )
        )

    logger.info(
        "Parsed %d valid unique articles (skipped %d)",
        len(parsed),
        len(skipped_reasons),
    )
    return parsed, skipped_reasons
