"""Loads and validates portal configuration from repos.yaml."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import ValidationError

from src.config.logging_config import get_logger
from src.config.models import PortalConfig, RepositoryConfig

logger = get_logger(__name__)

DEFAULT_CONFIG_PATH = Path("repos.yaml")


class ConfigLoadError(Exception):
    """Raised when repos.yaml cannot be loaded or is invalid."""


class MissingSecretError(ConfigLoadError):
    """Raised when a required webhook secret environment variable is not set."""


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> PortalConfig:
    """Load and validate portal configuration from a YAML file.

    Raises:
        ConfigLoadError: If the file is missing, unparseable, or fails validation.
        MissingSecretError: If any enabled repo's webhook_secret_env is not set.
    """
    if not path.exists():
        raise ConfigLoadError(f"Configuration file not found: {path}")

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigLoadError(f"Failed to parse {path}: {exc}") from exc

    if raw is None:
        raw = {}

    try:
        config = PortalConfig.model_validate(raw)
    except ValidationError as exc:
        raise ConfigLoadError(f"Invalid configuration in {path}:\n{exc}") from exc

    _validate_secrets(config)
    logger.info(
        "Configuration loaded",
        extra={
            "total_repos": len(config.repos),
            "enabled_repos": len(config.enabled_repos()),
        },
    )
    return config


def _validate_secrets(config: PortalConfig) -> None:
    """Ensure all enabled repos have their webhook secret env vars set."""
    missing: list[str] = []
    for repo in config.enabled_repos():
        if not os.environ.get(repo.webhook_secret_env):
            missing.append(
                f"  repo '{repo.name}' requires env var '{repo.webhook_secret_env}'"
            )
    if missing:
        raise MissingSecretError(
            "Missing webhook secret environment variables:\n" + "\n".join(missing)
        )


def get_webhook_secret(repo: RepositoryConfig) -> str:
    """Retrieve the webhook signing secret for a repository from the environment.

    Returns an empty string if not set (caller should handle this as an error
    unless validation is intentionally bypassed in tests).
    """
    return os.environ.get(repo.webhook_secret_env, "")


def handle_repo_removal(
    old_config: PortalConfig,
    new_config: PortalConfig,
    work_dir: Path,
    state_path: Path,
) -> list[str]:
    """Detect repos removed from config and clean up their working directories.

    Returns a list of repo names that were removed (triggering a full rebuild).
    """
    old_names = {r.name for r in old_config.repos}
    new_names = {r.name for r in new_config.repos}
    removed = old_names - new_names

    for name in removed:
        repo_dir = work_dir / name
        if repo_dir.exists():
            import shutil
            shutil.rmtree(repo_dir)
            logger.info("Removed working directory for deleted repo", extra={"repo": name})

    if removed:
        # Remove entries from state file
        from src.builder.state import load_state, save_state
        state = load_state(state_path)
        for name in removed:
            state.repos.pop(name, None)
        save_state(state, state_path)
        logger.info("Removed state entries for deleted repos", extra={"repos": list(removed)})

    return list(removed)
