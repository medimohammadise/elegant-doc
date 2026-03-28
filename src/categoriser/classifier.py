"""Document classifier — scans repo docs and classifies each .md file."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.categoriser import rules as _rules
from src.categoriser.rules import (
    Category,
    SpeckitSubCategory,
    classify_filepath,
)
from src.config.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class ClassifiedDocument:
    """A classified markdown document."""

    repo_name: str
    file_path: Path           # absolute path to the .md file
    relative_path: str        # path relative to docs_path root
    title: str                # inferred from first H1 or filename stem
    category: Category
    sub_category: SpeckitSubCategory | None = None
    url_slug: str = field(default="")

    def __post_init__(self):
        if not self.url_slug:
            self.url_slug = _make_slug(self.relative_path)


def classify_repo(
    repo_name: str,
    docs_root: Path,
) -> list[ClassifiedDocument]:
    """Scan all .md files under docs_root and classify each one.

    Args:
        repo_name: The portal display name for this repository.
        docs_root: Absolute path to the directory containing this repo's markdown files.

    Returns:
        A list of ClassifiedDocument records, one per .md file found.
    """
    if not docs_root.exists():
        logger.warning("Docs root does not exist", extra={"repo": repo_name, "path": str(docs_root)})
        return []

    documents: list[ClassifiedDocument] = []

    for md_file in sorted(docs_root.rglob("*.md")):
        # Skip files that are too large
        try:
            size = md_file.stat().st_size
        except OSError:
            continue

        if size > _rules.MAX_FILE_SIZE_BYTES:
            logger.warning(
                "Skipping oversized file",
                extra={"repo": repo_name, "file": str(md_file), "size_bytes": size},
            )
            continue

        relative = md_file.relative_to(docs_root)
        category, sub_category = classify_filepath(str(relative))
        title = _extract_title(md_file)

        doc = ClassifiedDocument(
            repo_name=repo_name,
            file_path=md_file,
            relative_path=str(relative),
            title=title,
            category=category,
            sub_category=sub_category,
        )
        documents.append(doc)
        logger.info(
            "Document classified",
            extra={
                "repo": repo_name,
                "file": str(relative),
                "category": category,
                "sub_category": sub_category,
            },
        )

    return documents


def _extract_title(md_file: Path) -> str:
    """Extract the first H1 heading from a markdown file, or fall back to the stem."""
    try:
        for line in md_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("# "):
                return line[2:].strip()
    except OSError:
        pass
    return md_file.stem.replace("-", " ").replace("_", " ").title()


def _make_slug(relative_path: str) -> str:
    """Convert a relative file path to a URL-safe slug."""
    return relative_path.replace("\\", "/").removesuffix(".md").lower()
