"""Classification rule constants for document categorisation."""

from __future__ import annotations

from enum import Enum


class Category(str, Enum):
    SPECKIT = "speckit"
    PROJECT_DOCS = "project-docs"
    GENERAL = "general"


class SpeckitSubCategory(str, Enum):
    SPECIFICATION = "specification"
    PLAN = "plan"
    TASKS = "tasks"
    IMPLEMENTATION = "implementation"


# Speckit keyword patterns matched against the filename (case-insensitive).
# Order matters: first match wins.
SPECKIT_RULES: list[tuple[str, SpeckitSubCategory]] = [
    ("spec", SpeckitSubCategory.SPECIFICATION),
    ("plan", SpeckitSubCategory.PLAN),
    ("task", SpeckitSubCategory.TASKS),
    ("implement", SpeckitSubCategory.IMPLEMENTATION),
]

# Sidebar display order for Speckit sub-categories (used by pages_gen)
SPECKIT_ORDER: list[SpeckitSubCategory] = [
    SpeckitSubCategory.SPECIFICATION,
    SpeckitSubCategory.PLAN,
    SpeckitSubCategory.TASKS,
    SpeckitSubCategory.IMPLEMENTATION,
]

# Project Docs: exact filename matches (case-insensitive, with or without .md extension)
PROJECT_DOCS_FILENAMES: frozenset[str] = frozenset({
    "agent",
    "constitution",
    "contributing",
    "readme",
})

# Maximum file size that will be classified (bytes). Files larger than this are skipped.
MAX_FILE_SIZE_BYTES: int = 5 * 1024 * 1024  # 5 MB


def classify_filepath(relative_path: str) -> tuple[Category, SpeckitSubCategory | None]:
    """Classify a markdown file using its full relative path (directory + filename).

    Rules are applied in priority order:
    1. Speckit keyword in any directory component of the path (e.g. files inside spec/)
    2. Speckit keyword in the filename stem
    3. Project Docs exact filename match
    4. General catch-all

    Args:
        relative_path: Path relative to the repo docs root, e.g. "spec/api.md".
    """
    from pathlib import Path as _Path
    parts = _Path(relative_path).parts  # e.g. ("spec", "api.md")
    filename = parts[-1]
    directories = parts[:-1]  # all components except the filename

    # Priority 1 — Speckit keyword in any directory name
    for dir_part in directories:
        dir_lower = dir_part.lower()
        for keyword, sub_category in SPECKIT_RULES:
            if keyword in dir_lower:
                return Category.SPECKIT, sub_category

    # Priority 2 — Speckit keyword in filename
    return classify_filename(filename)


def classify_filename(filename: str) -> tuple[Category, SpeckitSubCategory | None]:
    """Classify a markdown filename into a Category and optional SpeckitSubCategory.

    Rules are applied in priority order:
    1. Speckit patterns (keyword in filename stem)
    2. Project Docs (exact stem match against known governance filenames)
    3. General (catch-all)

    Args:
        filename: The bare filename, e.g. "spec.md" or "CONTRIBUTING.md".
    """
    stem = _stem(filename).lower()

    # Priority 1 — Speckit keyword match
    for keyword, sub_category in SPECKIT_RULES:
        if keyword in stem:
            return Category.SPECKIT, sub_category

    # Priority 2 — Project Docs exact match
    if stem in PROJECT_DOCS_FILENAMES:
        return Category.PROJECT_DOCS, None

    # Priority 3 — General catch-all
    return Category.GENERAL, None


def _stem(filename: str) -> str:
    """Return the filename without its extension."""
    parts = filename.rsplit(".", 1)
    return parts[0] if len(parts) > 1 else filename
