"""Git clone/pull operations for registered repositories."""

from __future__ import annotations

import subprocess
from pathlib import Path

from src.config.logging_config import SyncError, get_logger
from src.config.models import RepositoryConfig

logger = get_logger(__name__)

DEFAULT_WORK_DIR = Path(".repos")


def sync_repo(repo: RepositoryConfig, work_dir: Path = DEFAULT_WORK_DIR) -> Path:
    """Clone the repository if it doesn't exist locally, otherwise pull latest changes.

    Returns the path to the cloned repository directory.

    Raises:
        SyncError: If the git operation fails.
    """
    repo_dir = work_dir / repo.name
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        if repo_dir.exists():
            _pull(repo, repo_dir)
        else:
            _clone(repo, repo_dir)
    except SyncError:
        raise
    except Exception as exc:
        raise SyncError(f"Unexpected error syncing repo '{repo.name}': {exc}") from exc

    return repo_dir


def sync_all_repos(
    repos: list[RepositoryConfig],
    work_dir: Path = DEFAULT_WORK_DIR,
) -> dict[str, Path | Exception]:
    """Sync all given repositories. Continues on failure; returns results per repo.

    Returns:
        Dict mapping repo name → cloned path (on success) or Exception (on failure).
    """
    results: dict[str, Path | Exception] = {}
    for repo in repos:
        try:
            results[repo.name] = sync_repo(repo, work_dir)
            logger.info("Repo synced successfully", extra={"repo": repo.name})
        except SyncError as exc:
            logger.warning(
                "Repo sync failed — skipping",
                extra={"repo": repo.name, "error": str(exc)},
            )
            results[repo.name] = exc
    return results


def get_head_commit(repo_dir: Path) -> str | None:
    """Return the current HEAD commit SHA of a cloned repository, or None on error."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError:
        return None


def get_remote_head_commit(repo: RepositoryConfig) -> str | None:
    """Return the remote HEAD commit SHA without cloning (uses git ls-remote)."""
    try:
        result = subprocess.run(
            ["git", "ls-remote", repo.git_url, f"refs/heads/{repo.default_branch}"],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        line = result.stdout.strip()
        if line:
            return line.split()[0]
        return None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None


def _clone(repo: RepositoryConfig, repo_dir: Path) -> None:
    logger.info("Cloning repository", extra={"repo": repo.name, "url": repo.git_url})
    result = subprocess.run(
        [
            "git", "clone",
            "--branch", repo.default_branch,
            "--single-branch",
            "--depth", "1",
            repo.git_url,
            str(repo_dir),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SyncError(
            f"git clone failed for '{repo.name}': {result.stderr.strip()}"
        )
    logger.info("Repository cloned", extra={"repo": repo.name, "path": str(repo_dir)})


def _pull(repo: RepositoryConfig, repo_dir: Path) -> None:
    logger.info("Pulling latest changes", extra={"repo": repo.name})
    result = subprocess.run(
        ["git", "-C", str(repo_dir), "pull", "--ff-only", "origin", repo.default_branch],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SyncError(
            f"git pull failed for '{repo.name}': {result.stderr.strip()}"
        )
    logger.info("Repository updated", extra={"repo": repo.name})
