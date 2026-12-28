from __future__ import annotations

from pathlib import Path

from optibot.models import MarkdownDocument


class FileRepository:
    """Persist converted Markdown articles to the local workspace."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def save_documents(self, documents: list[MarkdownDocument]) -> list[Path]:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        saved_paths: list[Path] = []
        used_filenames: set[str] = set()

        for doc in documents:
            filename = f"{doc.slug}.md"
            if filename in used_filenames:
                suffix = doc.article_id or str(len(used_filenames) + 1)
                filename = f"{doc.slug}-{suffix}.md"
            used_filenames.add(filename)

            target = self.base_dir / filename
            target.write_text(doc.markdown, encoding="utf-8", newline="\n")
            saved_paths.append(target)

        return saved_paths

    def list_markdown_files(self) -> list[Path]:
        if not self.base_dir.exists():
            return []
        return sorted(self.base_dir.glob("*.md"))
