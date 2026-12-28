from __future__ import annotations

import json
import re

from markdownify import MarkdownConverter

from optibot.models import MarkdownDocument, ParsedArticle
from optibot.utils.hashing import compute_content_hash


class _SupportMarkdownConverter(MarkdownConverter):
    """Preserve fenced code languages and clean headings/lists/tables."""

    def convert_pre(self, el, text, parent_tags):  # type: ignore[override]
        code_el = el.find("code")
        language = ""
        if code_el is not None:
            classes = code_el.get("class") or []
            if isinstance(classes, str):
                classes = classes.split()
            for cls in classes:
                if cls.startswith("language-"):
                    language = cls.removeprefix("language-").strip()
                    break
                if cls.startswith("lang-"):
                    language = cls.removeprefix("lang-").strip()
                    break
            raw_code = code_el.get_text()
        else:
            raw_code = el.get_text()

        cleaned_code = raw_code.strip("\n")
        if not cleaned_code:
            return ""
        return f"\n\n```{language}\n{cleaned_code}\n```\n\n"


def _html_to_markdown(html: str) -> str:
    converter = _SupportMarkdownConverter(
        heading_style="ATX",
        bullets="-",
        strong_em_symbol="*",
        escape_asterisks=False,
        escape_underscores=False,
    )
    md = converter.convert(html)
    md = md.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse trailing whitespace per line and excessive blank lines.
    lines = [line.rstrip() for line in md.splitlines()]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized


def convert_article_to_markdown(article: ParsedArticle) -> MarkdownDocument:
    """Convert a cleaned ParsedArticle into standardized Markdown with metadata and Article URL."""
    body_md = _html_to_markdown(article.cleaned_html)

    # Avoid duplicating the H1 title if the body already begins with an identical H1.
    expected_h1 = f"# {article.title}"
    first_line = body_md.splitlines()[0].strip() if body_md else ""
    if first_line.lower() == expected_h1.lower():
        content_section = body_md
    else:
        content_section = f"{expected_h1}\n\n{body_md}" if body_md else expected_h1

    frontmatter_lines = [
        "---",
        f"title: {json.dumps(article.title, ensure_ascii=False)}",
        f"slug: {json.dumps(article.slug, ensure_ascii=False)}",
        f"source_url: {json.dumps(article.url, ensure_ascii=False)}",
    ]
    if article.article_id:
        frontmatter_lines.append(
            f"article_id: {json.dumps(article.article_id, ensure_ascii=False)}"
        )
    if article.updated_at:
        frontmatter_lines.append(
            f"updated_at: {json.dumps(article.updated_at, ensure_ascii=False)}"
        )
    frontmatter_lines.append("---")

    full_markdown = (
        "\n".join(frontmatter_lines)
        + "\n\n"
        + content_section
        + f"\n\nArticle URL: {article.url}\n"
    )
    content_hash = compute_content_hash(full_markdown)

    return MarkdownDocument(
        article_id=article.article_id,
        title=article.title,
        slug=article.slug,
        url=article.url,
        markdown=full_markdown,
        content_hash=content_hash,
        updated_at=article.updated_at,
    )
