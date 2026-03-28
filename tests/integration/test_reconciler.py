"""Integration tests: reconciler detects drifted repos."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.builder.reconciler import reconcile_all
from src.builder.state import PortalState, RepoState
from src.config.models import RepositoryConfig


def _make_repo(name: str) -> RepositoryConfig:
    return RepositoryConfig(
        name=name,
        git_url="https://github.com/org/repo.git",
        webhook_secret_env="SECRET",
    )


class TestReconcileAll:
    def test_flags_repo_with_missing_work_dir(self, tmp_path: Path):
        """A repo whose working directory doesn't exist should be flagged."""
        state = PortalState()
        repos = [_make_repo("missing-repo")]
        drifted = reconcile_all(repos, tmp_path, state)
        assert "missing-repo" in drifted

    def test_flags_repo_with_drifted_commit(self, tmp_path: Path):
        """A repo whose local HEAD differs from last indexed commit should be flagged."""
        import subprocess

        # Create a minimal git repo in work_dir/test-repo
        repo_dir = tmp_path / "test-repo"
        repo_dir.mkdir()
        subprocess.run(["git", "init", str(repo_dir)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo_dir), "config", "user.email", "test@test.com"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo_dir), "config", "user.name", "Test"], check=True, capture_output=True)
        (repo_dir / "README.md").write_text("# Hello")
        subprocess.run(["git", "-C", str(repo_dir), "add", "."], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo_dir), "commit", "-m", "init"], check=True, capture_output=True)

        # State records an old (different) commit
        state = PortalState(
            repos={"test-repo": RepoState(last_indexed_commit="0000000000000000")}
        )
        repos = [_make_repo("test-repo")]
        drifted = reconcile_all(repos, tmp_path, state)
        assert "test-repo" in drifted

    def test_does_not_flag_up_to_date_repo(self, tmp_path: Path):
        """A repo whose HEAD matches the last indexed commit should NOT be flagged."""
        import subprocess

        repo_dir = tmp_path / "up-to-date-repo"
        repo_dir.mkdir()
        subprocess.run(["git", "init", str(repo_dir)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo_dir), "config", "user.email", "t@t.com"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo_dir), "config", "user.name", "T"], check=True, capture_output=True)
        (repo_dir / "README.md").write_text("# Hello")
        subprocess.run(["git", "-C", str(repo_dir), "add", "."], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo_dir), "commit", "-m", "init"], check=True, capture_output=True)

        # Get the actual HEAD
        result = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True
        )
        current_commit = result.stdout.strip()

        state = PortalState(
            repos={"up-to-date-repo": RepoState(last_indexed_commit=current_commit)}
        )
        repos = [_make_repo("up-to-date-repo")]
        drifted = reconcile_all(repos, tmp_path, state)
        assert "up-to-date-repo" not in drifted

    def test_empty_repo_list_returns_empty(self, tmp_path: Path):
        state = PortalState()
        drifted = reconcile_all([], tmp_path, state)
        assert drifted == []
