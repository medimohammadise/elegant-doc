"""Stage repo markdown files into the MkDocs docs/ directory before building."""

from __future__ import annotations

import shutil
from pathlib import Path

from src.categoriser.classifier import ClassifiedDocument, classify_repo
from src.categoriser.pages_gen import (
    CATEGORY_TITLES,
    SPECKIT_SUBCATEGORY_TITLES,
    generate_pages_for_repo,
)
from src.categoriser.rules import Category
from src.config.logging_config import get_logger
from src.config.models import PortalConfig

logger = get_logger(__name__)

REPOS_STAGE_DIR = "repos"  # sub-directory under docs/ where repo content lands


def stage_all_repos(
    config: PortalConfig,
    work_dir: Path,
    docs_dir: Path,
) -> None:
    """Copy classified markdown files from all repos into docs/{repo_name}/...

    This populates the MkDocs docs/ directory so mkdocs build sees repo content
    as regular files — no plugin file injection needed.

    Clears any previously staged content for each repo before re-staging.
    """
    for repo in config.enabled_repos():
        repo_work_dir = work_dir / repo.name
        docs_root = (
            repo_work_dir / repo.docs_path
            if repo.docs_path != "."
            else repo_work_dir
        )

        if not docs_root.exists():
            logger.warning(
                "Repo docs path not found — skipping staging",
                extra={"repo": repo.name, "path": str(docs_root)},
            )
            continue

        documents = classify_repo(repo.name, docs_root)
        if not documents:
            logger.warning("No markdown files found in repo", extra={"repo": repo.name})
            continue

        # Clear previous staged content for this repo
        staged_repo_dir = docs_dir / repo.name
        if staged_repo_dir.exists():
            shutil.rmtree(staged_repo_dir)
        staged_repo_dir.mkdir(parents=True)

        # Copy each document to its staged location
        for doc in documents:
            dest = _staged_path(doc, docs_dir)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(doc.file_path, dest)

        # Generate .pages ordering files in the staged directory
        generate_pages_for_repo(documents, staged_repo_dir)

        logger.info(
            "Repo staged successfully",
            extra={"repo": repo.name, "files": len(documents)},
        )


def _staged_path(doc: ClassifiedDocument, docs_dir: Path) -> Path:
    """Compute the destination path for a document inside docs/."""
    parts: list[str] = [doc.repo_name, CATEGORY_TITLES[doc.category]]

    if doc.category == Category.SPECKIT and doc.sub_category:
        parts.append(SPECKIT_SUBCATEGORY_TITLES[doc.sub_category])

    parts.append(Path(doc.relative_path).name)
    return docs_dir.joinpath(*parts)
