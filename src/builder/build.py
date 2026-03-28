"""MkDocs build orchestration with atomic site swap for zero-downtime updates."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from src.builder.stage import stage_all_repos
from src.builder.state import mark_full_build_complete
from src.config.logging_config import BuildError, get_logger
from src.config.models import PortalConfig

logger = get_logger(__name__)

MAX_RETAINED_BUILDS = 3


def build_portal(
    config: PortalConfig,
    work_dir: Path,
    site_dir: Path,
    state_path: Path,
    mkdocs_config: Path = Path("mkdocs.yml"),
) -> Path:
    """Run mkdocs build and atomically swap the site symlink.

    Build flow:
    1. Build to a timestamped staging directory under site_dir/builds/.
    2. Atomically swap site_dir/current symlink to the new build.
    3. Prune old builds, keeping MAX_RETAINED_BUILDS.

    Returns the path to the newly built site directory.

    Raises:
        BuildError: If mkdocs build fails.
    """
    site_dir.mkdir(parents=True, exist_ok=True)
    builds_dir = site_dir / "builds"
    builds_dir.mkdir(exist_ok=True)

    # Stage repo files into docs/ before building
    docs_dir = Path(mkdocs_config).parent / "docs"
    docs_dir.mkdir(exist_ok=True)
    logger.info("Staging repo docs", extra={"docs_dir": str(docs_dir)})
    stage_all_repos(config, work_dir, docs_dir)

    timestamp = int(time.time())
    staging_dir = builds_dir / f"site-{timestamp}"

    logger.info("Starting MkDocs build", extra={"staging": str(staging_dir)})
    _run_mkdocs_build(staging_dir, mkdocs_config)
    logger.info("MkDocs build completed", extra={"staging": str(staging_dir)})

    _atomic_swap(site_dir / "current", staging_dir)
    logger.info("Site symlink updated", extra={"current": str(site_dir / "current")})

    _prune_old_builds(builds_dir)

    from src.builder.state import load_state
    state = load_state(state_path)
    mark_full_build_complete(state, state_path)

    return staging_dir


def _run_mkdocs_build(output_dir: Path, mkdocs_config: Path) -> None:
    """Invoke mkdocs build, writing output to output_dir."""
    result = subprocess.run(
        ["mkdocs", "build", "--config-file", str(mkdocs_config), "--site-dir", str(output_dir)],
        capture_output=True,
        text=True,
        env={**os.environ, "SITE_DIR": str(output_dir)},
    )
    if result.returncode != 0:
        raise BuildError(
            f"mkdocs build failed (exit {result.returncode}):\n{result.stderr.strip()}"
        )


def _atomic_swap(current_link: Path, new_target: Path) -> None:
    """Atomically update current_link to point to new_target.

    Uses a temporary symlink + rename to ensure the swap is atomic on POSIX systems.
    """
    tmp_link = current_link.parent / f"{current_link.name}.tmp"

    # Create temp symlink pointing to new target
    if tmp_link.exists() or tmp_link.is_symlink():
        tmp_link.unlink()
    os.symlink(new_target.resolve(), tmp_link)

    # Atomic rename (POSIX: os.rename is atomic if on same filesystem)
    os.replace(tmp_link, current_link)


def _prune_old_builds(builds_dir: Path) -> None:
    """Remove all but the most recent MAX_RETAINED_BUILDS build directories."""
    build_dirs = sorted(
        [d for d in builds_dir.iterdir() if d.is_dir() and d.name.startswith("site-")],
        key=lambda d: d.stat().st_mtime,
    )
    to_remove = build_dirs[:-MAX_RETAINED_BUILDS] if len(build_dirs) > MAX_RETAINED_BUILDS else []
    for old_dir in to_remove:
        shutil.rmtree(old_dir, ignore_errors=True)
        logger.info("Pruned old build directory", extra={"path": str(old_dir)})
