"""Portal state file — tracks last-indexed commit hashes and build timestamps."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field

from src.config.logging_config import get_logger

logger = get_logger(__name__)

DEFAULT_STATE_PATH = Path(".portal-state.yaml")


class RepoState(BaseModel):
    """Per-repository sync state."""

    last_indexed_commit: Optional[str] = None
    last_build_time: Optional[datetime] = None
    status: str = "unknown"  # synced | sync_failed | building


class PortalState(BaseModel):
    """Full portal runtime state persisted to disk."""

    last_full_build: Optional[datetime] = None
    repos: dict[str, RepoState] = Field(default_factory=dict)


def load_state(path: Path = DEFAULT_STATE_PATH) -> PortalState:
    """Load portal state from disk. Returns an empty state if the file doesn't exist."""
    if not path.exists():
        return PortalState()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return PortalState.model_validate(raw)
    except Exception as exc:
        logger.warning("Failed to load portal state, starting fresh", extra={"error": str(exc)})
        return PortalState()


def save_state(state: PortalState, path: Path = DEFAULT_STATE_PATH) -> None:
    """Persist portal state to disk."""
    data = state.model_dump(mode="json")
    path.write_text(yaml.dump(data, default_flow_style=False), encoding="utf-8")


def mark_repo_synced(
    repo_name: str,
    commit: str,
    state: PortalState,
    path: Path = DEFAULT_STATE_PATH,
) -> None:
    """Record a successful sync for a repository and persist."""
    state.repos[repo_name] = RepoState(
        last_indexed_commit=commit,
        last_build_time=datetime.now(timezone.utc),
        status="synced",
    )
    save_state(state, path)


def mark_repo_failed(
    repo_name: str,
    state: PortalState,
    path: Path = DEFAULT_STATE_PATH,
) -> None:
    """Record a sync failure for a repository and persist."""
    existing = state.repos.get(repo_name, RepoState())
    state.repos[repo_name] = RepoState(
        last_indexed_commit=existing.last_indexed_commit,
        last_build_time=existing.last_build_time,
        status="sync_failed",
    )
    save_state(state, path)


def mark_full_build_complete(
    state: PortalState,
    path: Path = DEFAULT_STATE_PATH,
) -> None:
    """Record the completion time of a full portal build."""
    state.last_full_build = datetime.now(timezone.utc)
    save_state(state, path)
