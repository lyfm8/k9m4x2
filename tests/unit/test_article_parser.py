from __future__ import annotations

from optibot.models import RawArticle
from optibot.scraper.article_parser import (
    clean_article_html,
    generate_slug,
    normalize_url,
    parse_and_deduplicate_articles,
)


BASE_URL = "https://support.optisigns.com"


def test_generate_slug_normalizes_punctuation_and_spaces() -> None:
    assert (
        generate_slug("How to Add a YouTube Video (2026)!")
        == "how-to-add-a-youtube-video-2026"
    )
    assert generate_slug("  Show YouTube video's subtitle/closed caption ") == (
        "show-youtube-videos-subtitle-closed-caption"
    )


def test_normalize_url_resolves_relative_and_preserves_anchors() -> None:
    assert (
        normalize_url("/hc/en-us/articles/123-demo", BASE_URL)
        == "https://support.optisigns.com/hc/en-us/articles/123-demo"
    )
    assert normalize_url("#section-1", BASE_URL) == "#section-1"
    assert (
        normalize_url("https://example.com/guide?ref=1#top", BASE_URL)
        == "https://example.com/guide?ref=1#top"
    )


def test_clean_article_html_removes_nav_footer_ads_cookies_and_scripts() -> None:
    noisy_html = """
    <header><nav><a href="/home">Home</a></nav></header>
    <div class="cookie-banner">Accept cookies</div>
    <aside class="sidebar">Related links</aside>
    <div class="ad-container">Buy now!</div>
    <script>alert('xss')</script>
    <style>.x { color: red; }</style>
    <article>
      <h2>Step 1</h2>
      <p>Open <a href="/hc/en-us/articles/111-setup">Setup Guide</a>.</p>
      <img src="/hc/article_attachments/999/img.png" alt="Dashboard screenshot" />
      <pre><code class="language-bash">echo "hello"</code></pre>
    </article>
    <footer>Copyright OptiSigns</footer>
    """
    cleaned = clean_article_html(noisy_html, BASE_URL)
    assert "Home" not in cleaned
    assert "Accept cookies" not in cleaned
    assert "Related links" not in cleaned
    assert "Buy now!" not in cleaned
    assert "alert(" not in cleaned
    assert "Copyright OptiSigns" not in cleaned
    assert "Step 1" in cleaned
    assert "https://support.optisigns.com/hc/en-us/articles/111-setup" in cleaned
    assert "https://support.optisigns.com/hc/article_attachments/999/img.png" in cleaned
    assert 'echo "hello"' in cleaned


def test_clean_article_html_handles_broken_html_safely() -> None:
    broken = "<div><h2>Unclosed heading<p>Paragraph text <b>bold"
    cleaned = clean_article_html(broken, BASE_URL)
    assert "Unclosed heading" in cleaned
    assert "Paragraph text" in cleaned


def test_parse_and_deduplicate_rejects_empty_title_empty_body_draft_and_duplicates() -> None:
    raw = [
        RawArticle(
            article_id="1",
            title="How to Use YouTube with OptiSigns",
            url="https://support.optisigns.com/hc/en-us/articles/1-youtube",
            body_html="<p>Play YouTube videos easily on your screen.</p>",
            updated_at="2026-11-25T18:07:32Z",
            draft=False,
        ),
        # Duplicate ID
        RawArticle(
            article_id="1",
            title="How to Use YouTube with OptiSigns (dup id)",
            url="https://support.optisigns.com/hc/en-us/articles/1-youtube-alt",
            body_html="<p>Duplicate by ID</p>",
            updated_at="2026-11-25T18:07:32Z",
            draft=False,
        ),
        # Duplicate URL (trailing slash / query difference)
        RawArticle(
            article_id="2",
            title="How to Use YouTube with OptiSigns (dup url)",
            url="https://support.optisigns.com/hc/en-us/articles/1-youtube/",
            body_html="<p>Duplicate by URL</p>",
            updated_at="2026-11-25T18:07:32Z",
            draft=False,
        ),
        # Missing title
        RawArticle(
            article_id="3",
            title="   ",
            url="https://support.optisigns.com/hc/en-us/articles/3-no-title",
            body_html="<p>Body without title</p>",
            updated_at="2026-11-25T18:07:32Z",
            draft=False,
        ),
        # Empty body after stripping HTML
        RawArticle(
            article_id="4",
            title="Empty Body Article",
            url="https://support.optisigns.com/hc/en-us/articles/4-empty",
            body_html="<div><script>noop()</script>   </div>",
            updated_at="2026-11-25T18:07:32Z",
            draft=False,
        ),
        # Draft article
        RawArticle(
            article_id="5",
            title="Draft Article",
            url="https://support.optisigns.com/hc/en-us/articles/5-draft",
            body_html="<p>Should be skipped because draft=True</p>",
            updated_at="2026-11-25T18:07:32Z",
            draft=True,
        ),
    ]

    parsed, skipped = parse_and_deduplicate_articles(raw, BASE_URL)
    assert len(parsed) == 1
    assert parsed[0].article_id == "1"
    assert parsed[0].slug == "how-to-use-youtube-with-optisigns"
    assert len(skipped) == 5
