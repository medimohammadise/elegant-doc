"""Unit tests for .pages descriptor file generator."""

from pathlib import Path

import yaml
import pytest

from src.categoriser.classifier import ClassifiedDocument
from src.categoriser.pages_gen import generate_pages_for_repo, CATEGORY_TITLES
from src.categoriser.rules import Category, SpeckitSubCategory


def _make_doc(
    repo: str,
    filename: str,
    category: Category,
    sub: SpeckitSubCategory | None = None,
    tmp_path: Path = None,
) -> ClassifiedDocument:
    file_path = (tmp_path / filename) if tmp_path else Path(f"/tmp/{filename}")
    return ClassifiedDocument(
        repo_name=repo,
        file_path=file_path,
        relative_path=filename,
        title=filename.removesuffix(".md").title(),
        category=category,
        sub_category=sub,
    )


class TestGeneratePagesForRepo:
    def test_empty_documents_writes_nothing(self, tmp_path: Path):
        generate_pages_for_repo([], tmp_path)
        assert not (tmp_path / ".pages").exists()

    def test_creates_top_level_pages_file(self, tmp_path: Path):
        docs = [
            _make_doc("repo", "spec.md", Category.SPECKIT, SpeckitSubCategory.SPECIFICATION),
            _make_doc("repo", "AGENT.md", Category.PROJECT_DOCS),
            _make_doc("repo", "notes.md", Category.GENERAL),
        ]
        generate_pages_for_repo(docs, tmp_path)
        pages_file = tmp_path / ".pages"
        assert pages_file.exists()
        content = yaml.safe_load(pages_file.read_text())
        assert "Speckit" in content["nav"]
        assert "Project Docs" in content["nav"]
        assert "General" in content["nav"]

    def test_speckit_subcategory_order(self, tmp_path: Path):
        docs = [
            _make_doc("repo", "implement.md", Category.SPECKIT, SpeckitSubCategory.IMPLEMENTATION),
            _make_doc("repo", "spec.md", Category.SPECKIT, SpeckitSubCategory.SPECIFICATION),
            _make_doc("repo", "tasks.md", Category.SPECKIT, SpeckitSubCategory.TASKS),
            _make_doc("repo", "plan.md", Category.SPECKIT, SpeckitSubCategory.PLAN),
        ]
        generate_pages_for_repo(docs, tmp_path)
        speckit_pages = tmp_path / "Speckit" / ".pages"
        assert speckit_pages.exists()
        content = yaml.safe_load(speckit_pages.read_text())
        nav = content["nav"]
        # Specification must come before Plan, Plan before Tasks, Tasks before Implementation
        assert nav.index("Specification") < nav.index("Plan")
        assert nav.index("Plan") < nav.index("Tasks")
        assert nav.index("Tasks") < nav.index("Implementation")

    def test_empty_speckit_sub_categories_omitted(self, tmp_path: Path):
        # Only spec and plan — no tasks or implementation
        docs = [
            _make_doc("repo", "spec.md", Category.SPECKIT, SpeckitSubCategory.SPECIFICATION),
            _make_doc("repo", "plan.md", Category.SPECKIT, SpeckitSubCategory.PLAN),
        ]
        generate_pages_for_repo(docs, tmp_path)
        speckit_pages = tmp_path / "Speckit" / ".pages"
        content = yaml.safe_load(speckit_pages.read_text())
        nav = content["nav"]
        assert "Specification" in nav
        assert "Plan" in nav
        assert "Tasks" not in nav
        assert "Implementation" not in nav

    def test_only_general_docs(self, tmp_path: Path):
        docs = [_make_doc("repo", "notes.md", Category.GENERAL)]
        generate_pages_for_repo(docs, tmp_path)
        pages_file = tmp_path / ".pages"
        content = yaml.safe_load(pages_file.read_text())
        assert content["nav"] == ["General"]
        assert "Speckit" not in content["nav"]
        assert "Project Docs" not in content["nav"]
