"""Generates .pages descriptor files for mkdocs-awesome-pages-plugin."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml

from src.categoriser.classifier import ClassifiedDocument
from src.categoriser.rules import (
    SPECKIT_ORDER,
    Category,
    SpeckitSubCategory,
)
from src.config.logging_config import get_logger

logger = get_logger(__name__)

# Sidebar display names for categories
CATEGORY_TITLES = {
    Category.SPECKIT: "Speckit",
    Category.PROJECT_DOCS: "Project Docs",
    Category.GENERAL: "General",
}

SPECKIT_SUBCATEGORY_TITLES = {
    SpeckitSubCategory.SPECIFICATION: "Specification",
    SpeckitSubCategory.PLAN: "Plan",
    SpeckitSubCategory.TASKS: "Tasks",
    SpeckitSubCategory.IMPLEMENTATION: "Implementation",
}


def generate_pages_for_repo(
    documents: list[ClassifiedDocument],
    repo_docs_root: Path,
) -> None:
    """Generate .pages descriptor files inside repo_docs_root for all categories.

    Creates one .pages file per category directory so that mkdocs-awesome-pages-plugin
    picks up the correct ordering and display names.

    Args:
        documents: Classified documents for a single repository.
        repo_docs_root: Root directory where the repo's docs are staged.
    """
    if not documents:
        return

    # Group documents by category and sub-category
    by_category: dict[Category, list[ClassifiedDocument]] = defaultdict(list)
    by_speckit_sub: dict[SpeckitSubCategory, list[ClassifiedDocument]] = defaultdict(list)

    for doc in documents:
        by_category[doc.category].append(doc)
        if doc.category == Category.SPECKIT and doc.sub_category:
            by_speckit_sub[doc.sub_category].append(doc)

    # Build top-level navigation order for this repo
    nav_order: list[str] = []

    if Category.SPECKIT in by_category:
        nav_order.append(CATEGORY_TITLES[Category.SPECKIT])
        _write_speckit_pages(by_speckit_sub, repo_docs_root)

    if Category.PROJECT_DOCS in by_category:
        nav_order.append(CATEGORY_TITLES[Category.PROJECT_DOCS])

    if Category.GENERAL in by_category:
        nav_order.append(CATEGORY_TITLES[Category.GENERAL])

    # Write top-level .pages for this repo
    _write_pages_file(repo_docs_root, nav_order)
    logger.info(
        "Generated .pages for repo",
        extra={"root": str(repo_docs_root), "categories": nav_order},
    )


def _write_speckit_pages(
    by_sub: dict[SpeckitSubCategory, list[ClassifiedDocument]],
    repo_docs_root: Path,
) -> None:
    """Write .pages files inside the Speckit category directory."""
    speckit_dir = repo_docs_root / CATEGORY_TITLES[Category.SPECKIT]
    speckit_dir.mkdir(parents=True, exist_ok=True)

    # Ordered list of sub-category titles that actually have documents
    sub_order = [
        SPECKIT_SUBCATEGORY_TITLES[sub]
        for sub in SPECKIT_ORDER
        if sub in by_sub
    ]
    _write_pages_file(speckit_dir, sub_order)


def _write_pages_file(directory: Path, nav_titles: list[str]) -> None:
    """Write a .pages YAML file specifying navigation order."""
    if not nav_titles:
        return
    directory.mkdir(parents=True, exist_ok=True)
    pages_path = directory / ".pages"
    content = yaml.dump({"nav": nav_titles}, default_flow_style=False, allow_unicode=True)
    pages_path.write_text(content, encoding="utf-8")
