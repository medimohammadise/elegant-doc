"""Unit tests for the document classifier and classification rules."""

import textwrap
from pathlib import Path

import pytest

from src.categoriser.rules import Category, SpeckitSubCategory, classify_filename
from src.categoriser.classifier import ClassifiedDocument, classify_repo, _extract_title


class TestClassifyFilename:
    # --- Speckit rules ---
    def test_spec_keyword_maps_to_specification(self):
        cat, sub = classify_filename("spec.md")
        assert cat == Category.SPECKIT
        assert sub == SpeckitSubCategory.SPECIFICATION

    def test_plan_keyword_maps_to_plan(self):
        cat, sub = classify_filename("plan.md")
        assert cat == Category.SPECKIT
        assert sub == SpeckitSubCategory.PLAN

    def test_task_keyword_maps_to_tasks(self):
        cat, sub = classify_filename("tasks.md")
        assert cat == Category.SPECKIT
        assert sub == SpeckitSubCategory.TASKS

    def test_implement_keyword_maps_to_implementation(self):
        cat, sub = classify_filename("implementation.md")
        assert cat == Category.SPECKIT
        assert sub == SpeckitSubCategory.IMPLEMENTATION

    def test_speckit_match_is_case_insensitive(self):
        cat, sub = classify_filename("SPEC.md")
        assert cat == Category.SPECKIT

    def test_spec_keyword_in_compound_name(self):
        cat, sub = classify_filename("feature-spec-v2.md")
        assert cat == Category.SPECKIT
        assert sub == SpeckitSubCategory.SPECIFICATION

    # --- Speckit priority ordering ---
    def test_spec_takes_priority_over_plan_in_stem(self):
        # "spec-plan.md" contains both "spec" and "plan"; spec should win (first rule)
        cat, sub = classify_filename("spec-plan.md")
        assert sub == SpeckitSubCategory.SPECIFICATION

    # --- Project Docs rules ---
    def test_agent_md_maps_to_project_docs(self):
        cat, sub = classify_filename("AGENT.md")
        assert cat == Category.PROJECT_DOCS
        assert sub is None

    def test_constitution_maps_to_project_docs(self):
        cat, sub = classify_filename("CONSTITUTION.md")
        assert cat == Category.PROJECT_DOCS

    def test_contributing_maps_to_project_docs(self):
        cat, sub = classify_filename("CONTRIBUTING.md")
        assert cat == Category.PROJECT_DOCS

    def test_readme_maps_to_project_docs(self):
        cat, sub = classify_filename("README.md")
        assert cat == Category.PROJECT_DOCS

    def test_project_docs_case_insensitive(self):
        cat, _ = classify_filename("readme.md")
        assert cat == Category.PROJECT_DOCS

    # --- General fallback ---
    def test_unknown_file_maps_to_general(self):
        cat, sub = classify_filename("architecture.md")
        assert cat == Category.GENERAL
        assert sub is None

    def test_file_without_extension_maps_to_general(self):
        cat, sub = classify_filename("notes")
        assert cat == Category.GENERAL

    # --- Edge cases ---
    def test_ambiguous_file_containing_agent_and_spec(self):
        # "agent-spec.md" — spec keyword wins due to priority ordering
        cat, sub = classify_filename("agent-spec.md")
        assert cat == Category.SPECKIT
        assert sub == SpeckitSubCategory.SPECIFICATION


class TestClassifyRepo:
    def test_classify_empty_directory(self, tmp_path: Path):
        docs = classify_repo("my-repo", tmp_path)
        assert docs == []

    def test_classify_mixed_files(self, tmp_path: Path):
        (tmp_path / "spec.md").write_text("# Spec\nContent")
        (tmp_path / "AGENT.md").write_text("# Agent\nContent")
        (tmp_path / "notes.md").write_text("# Notes\nContent")

        docs = classify_repo("my-repo", tmp_path)
        cats = {d.relative_path: d.category for d in docs}

        assert cats["spec.md"] == Category.SPECKIT
        assert cats["AGENT.md"] == Category.PROJECT_DOCS
        assert cats["notes.md"] == Category.GENERAL

    def test_skips_oversized_file(self, tmp_path: Path, monkeypatch):
        large_file = tmp_path / "huge.md"
        large_file.write_text("# Big File")

        from src.categoriser import rules
        monkeypatch.setattr(rules, "MAX_FILE_SIZE_BYTES", 1)

        docs = classify_repo("my-repo", tmp_path)
        slugs = [d.relative_path for d in docs]
        assert "huge.md" not in slugs

    def test_title_extracted_from_h1(self, tmp_path: Path):
        (tmp_path / "spec.md").write_text("# My Feature Spec\nContent here")
        docs = classify_repo("my-repo", tmp_path)
        assert docs[0].title == "My Feature Spec"

    def test_title_falls_back_to_filename_stem(self, tmp_path: Path):
        (tmp_path / "spec.md").write_text("No heading here")
        docs = classify_repo("my-repo", tmp_path)
        assert docs[0].title == "Spec"

    def test_missing_docs_root_returns_empty(self, tmp_path: Path):
        docs = classify_repo("my-repo", tmp_path / "nonexistent")
        assert docs == []
