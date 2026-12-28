from __future__ import annotations

from optibot.models import ParsedArticle
from optibot.scraper.markdown_converter import convert_article_to_markdown


def test_convert_article_to_markdown_preserves_structure_and_article_url() -> None:
    article = ParsedArticle(
        article_id="360051014713",
        title="How to Use YouTube with OptiSigns",
        slug="how-to-use-youtube-with-optisigns",
        url="https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns",
        cleaned_html="""
        <h2>Prerequisites</h2>
        <p>Use the <code>YouTube</code> app in <a href="https://app.optisigns.com">OptiSigns Portal</a>.</p>
        <ol>
          <li>Click <strong>Files/Assets</strong>.</li>
          <li>Select <em>Apps</em> and choose YouTube.</li>
        </ol>
        <h3>Embed Example</h3>
        <pre><code class="language-json">{"url": "https://youtu.be/abc"}</code></pre>
        <table>
          <thead><tr><th>Option</th><th>Description</th></tr></thead>
          <tbody><tr><td>Autoplay</td><td>Starts automatically</td></tr></tbody>
        </table>
        <p><img src="https://support.optisigns.com/img/yt.png" alt="YouTube App" /></p>
        """,
        updated_at="2026-11-25T18:07:32Z",
    )

    doc = convert_article_to_markdown(article)
    md = doc.markdown

    # YAML frontmatter
    assert md.startswith("---\n")
    assert 'title: "How to Use YouTube with OptiSigns"' in md
    assert 'slug: "how-to-use-youtube-with-optisigns"' in md
    assert (
        'source_url: "https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns"'
        in md
    )

    # Headings, lists, inline code, fenced code block, table, link, image
    assert "# How to Use YouTube with OptiSigns" in md
    assert "## Prerequisites" in md
    assert "### Embed Example" in md
    assert "`YouTube`" in md
    assert "[OptiSigns Portal](https://app.optisigns.com)" in md
    assert "1. Click **Files/Assets**." in md
    assert "```json" in md
    assert '{"url": "https://youtu.be/abc"}' in md
    assert "| Option | Description |" in md
    assert "![YouTube App](https://support.optisigns.com/img/yt.png)" in md

    # Mandatory trailing Article URL line
    assert md.strip().endswith(
        "Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns"
    )
    assert len(doc.content_hash) == 64
