"""Hourly reconciliation sweep — detects repos whose HEAD has drifted from the portal state."""

from __future__ import annotations

from pathlib import Path

from src.builder.state import PortalState
from src.builder.sync import get_head_commit, get_remote_head_commit
from src.config.logging_config import get_logger
from src.config.models import RepositoryConfig

logger = get_logger(__name__)

DEFAULT_WORK_DIR = Path(".repos")


def reconcile_all(
    repos: list[RepositoryConfig],
    work_dir: Path,
    state: PortalState,
) -> list[str]:
    """Compare the local cloned HEAD against the last indexed commit for each repo.

    Returns a list of repo names whose content has drifted and should be rebuilt.

    A repo is flagged for rebuild if:
    - Its working directory does not exist (first sync missed).
    - Its current HEAD commit differs from the last indexed commit in the state file.
    """
    drifted: list[str] = []

    for repo in repos:
        repo_dir = work_dir / repo.name
        last_indexed = state.repos.get(repo.name)

        if not repo_dir.exists():
            logger.info(
                "Repo not yet cloned — flagging for rebuild",
                extra={"repo": repo.name},
            )
            drifted.append(repo.name)
            continue

        current_commit = get_head_commit(repo_dir)
        if current_commit is None:
            logger.warning(
                "Cannot determine HEAD commit — flagging for rebuild",
                extra={"repo": repo.name},
            )
            drifted.append(repo.name)
            continue

        last_commit = last_indexed.last_indexed_commit if last_indexed else None

        if current_commit != last_commit:
            logger.info(
                "Repo HEAD has drifted from last indexed commit",
                extra={
                    "repo": repo.name,
                    "current": current_commit[:8],
                    "last_indexed": (last_commit or "none")[:8],
                },
            )
            drifted.append(repo.name)
        else:
            logger.info(
                "Repo is up to date — no rebuild needed",
                extra={"repo": repo.name, "commit": current_commit[:8]},
            )

    return drifted
