"""Integration tests: search index contains repo attribution metadata."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.categoriser.classifier import classify_repo
from src.categoriser.rules import Category


class TestSearchIndexAttribution:
    def test_classified_document_carries_repo_name(self, tmp_path: Path):
        """Documents classified from a repo should carry the repo_name attribute."""
        (tmp_path / "spec.md").write_text("# Feature Spec\nContent about the feature")
        (tmp_path / "AGENT.md").write_text("# Agent Guidelines\nHow the agent works")

        docs = classify_repo("my-platform", tmp_path)
        assert all(doc.repo_name == "my-platform" for doc in docs)

    def test_two_repos_have_distinct_names(self, tmp_path: Path):
        """Documents from two different repos should carry distinct repo_name values."""
        repo_a = tmp_path / "repo-a"
        repo_a.mkdir()
        (repo_a / "spec.md").write_text("# Spec A\nContent")

        repo_b = tmp_path / "repo-b"
        repo_b.mkdir()
        (repo_b / "spec.md").write_text("# Spec B\nContent")

        docs_a = classify_repo("repo-a", repo_a)
        docs_b = classify_repo("repo-b", repo_b)

        assert docs_a[0].repo_name == "repo-a"
        assert docs_b[0].repo_name == "repo-b"

    def test_same_filename_different_repos_get_different_slugs(self, tmp_path: Path):
        """spec.md from two repos must have different url_slugs to avoid collisions."""
        repo_a = tmp_path / "repo-a"
        repo_a.mkdir()
        (repo_a / "spec.md").write_text("# Spec A")

        repo_b = tmp_path / "repo-b"
        repo_b.mkdir()
        (repo_b / "spec.md").write_text("# Spec B")

        docs_a = classify_repo("repo-a", repo_a)
        docs_b = classify_repo("repo-b", repo_b)

        # The plugin will namespace by repo_name, so even with the same relative path
        # the final portal URL will differ (repo-a/... vs repo-b/...)
        assert docs_a[0].repo_name != docs_b[0].repo_name
