"""Unit tests for configuration models and loader."""

import os
import textwrap
from pathlib import Path

import pytest
import yaml

from src.config.models import PortalConfig, RepositoryConfig
from src.config.loader import ConfigLoadError, MissingSecretError, load_config


# ---------------------------------------------------------------------------
# RepositoryConfig validation
# ---------------------------------------------------------------------------

class TestRepositoryConfigValidation:
    def test_valid_config(self):
        repo = RepositoryConfig(
            name="my-repo",
            git_url="https://github.com/org/repo.git",
            webhook_secret_env="WEBHOOK_SECRET_MY_REPO",
        )
        assert repo.name == "my-repo"
        assert repo.docs_path == "."
        assert repo.default_branch == "main"
        assert repo.enabled is True

    def test_name_rejects_uppercase(self):
        with pytest.raises(ValueError, match="lowercase"):
            RepositoryConfig(
                name="MyRepo",
                git_url="https://github.com/org/repo.git",
                webhook_secret_env="SECRET",
            )

    def test_name_rejects_leading_hyphen(self):
        with pytest.raises(ValueError, match="hyphen"):
            RepositoryConfig(
                name="-my-repo",
                git_url="https://github.com/org/repo.git",
                webhook_secret_env="SECRET",
            )

    def test_name_rejects_trailing_hyphen(self):
        with pytest.raises(ValueError, match="hyphen"):
            RepositoryConfig(
                name="my-repo-",
                git_url="https://github.com/org/repo.git",
                webhook_secret_env="SECRET",
            )

    def test_name_allows_single_char(self):
        repo = RepositoryConfig(
            name="a",
            git_url="https://github.com/org/repo.git",
            webhook_secret_env="SECRET",
        )
        assert repo.name == "a"

    def test_name_allows_digits(self):
        repo = RepositoryConfig(
            name="repo123",
            git_url="https://github.com/org/repo.git",
            webhook_secret_env="SECRET",
        )
        assert repo.name == "repo123"

    def test_docs_path_rejects_traversal(self):
        with pytest.raises(ValueError, match="traversal"):
            RepositoryConfig(
                name="my-repo",
                git_url="https://github.com/org/repo.git",
                webhook_secret_env="SECRET",
                docs_path="../etc/passwd",
            )

    def test_docs_path_allows_subdirectory(self):
        repo = RepositoryConfig(
            name="my-repo",
            git_url="https://github.com/org/repo.git",
            webhook_secret_env="SECRET",
            docs_path="docs/api",
        )
        assert repo.docs_path == "docs/api"

    def test_git_url_rejects_empty(self):
        with pytest.raises(ValueError, match="empty"):
            RepositoryConfig(
                name="my-repo",
                git_url="   ",
                webhook_secret_env="SECRET",
            )


# ---------------------------------------------------------------------------
# PortalConfig validation
# ---------------------------------------------------------------------------

class TestPortalConfigValidation:
    def _make_repo(self, name: str) -> dict:
        return {
            "name": name,
            "git_url": "https://github.com/org/repo.git",
            "webhook_secret_env": f"SECRET_{name.upper().replace('-', '_')}",
        }

    def test_duplicate_repo_names_rejected(self):
        with pytest.raises(ValueError, match="unique"):
            PortalConfig(repos=[
                RepositoryConfig(**self._make_repo("alpha")),
                RepositoryConfig(**self._make_repo("alpha")),
            ])

    def test_empty_repos_allowed(self):
        config = PortalConfig(repos=[])
        assert config.repos == []

    def test_enabled_repos_filters_disabled(self):
        config = PortalConfig(repos=[
            RepositoryConfig(**self._make_repo("active"), enabled=True),
            RepositoryConfig(**self._make_repo("inactive"), enabled=False),
        ])
        enabled = config.enabled_repos()
        assert len(enabled) == 1
        assert enabled[0].name == "active"

    def test_get_repo_returns_correct(self):
        config = PortalConfig(repos=[
            RepositoryConfig(**self._make_repo("alpha")),
            RepositoryConfig(**self._make_repo("beta")),
        ])
        assert config.get_repo("alpha").name == "alpha"
        assert config.get_repo("beta").name == "beta"
        assert config.get_repo("gamma") is None


# ---------------------------------------------------------------------------
# ConfigLoader
# ---------------------------------------------------------------------------

class TestConfigLoader:
    def test_load_valid_yaml(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("WEBHOOK_SECRET_PLATFORM", "secret")
        config_file = tmp_path / "repos.yaml"
        config_file.write_text(textwrap.dedent("""
            repos:
              - name: platform
                git_url: https://github.com/org/platform.git
                webhook_secret_env: WEBHOOK_SECRET_PLATFORM
        """))
        config = load_config(config_file)
        assert len(config.repos) == 1
        assert config.repos[0].name == "platform"

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(ConfigLoadError, match="not found"):
            load_config(tmp_path / "nonexistent.yaml")

    def test_invalid_yaml_raises(self, tmp_path: Path):
        config_file = tmp_path / "repos.yaml"
        config_file.write_text("repos: [unclosed")
        with pytest.raises(ConfigLoadError, match="parse"):
            load_config(config_file)

    def test_missing_secret_env_raises(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("WEBHOOK_SECRET_PLATFORM", raising=False)
        config_file = tmp_path / "repos.yaml"
        config_file.write_text(textwrap.dedent("""
            repos:
              - name: platform
                git_url: https://github.com/org/platform.git
                webhook_secret_env: WEBHOOK_SECRET_PLATFORM
        """))
        with pytest.raises(MissingSecretError, match="WEBHOOK_SECRET_PLATFORM"):
            load_config(config_file)

    def test_disabled_repo_skips_secret_validation(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("WEBHOOK_SECRET_PLATFORM", raising=False)
        config_file = tmp_path / "repos.yaml"
        config_file.write_text(textwrap.dedent("""
            repos:
              - name: platform
                git_url: https://github.com/org/platform.git
                webhook_secret_env: WEBHOOK_SECRET_PLATFORM
                enabled: false
        """))
        config = load_config(config_file)
        assert config.repos[0].enabled is False
