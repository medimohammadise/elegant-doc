"""Rebuild job queue with per-repo deduplication and rate limiting."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Coroutine

from src.config.logging_config import get_logger

logger = get_logger(__name__)

RATE_LIMIT_SECONDS = 60  # minimum seconds between rebuilds for the same repo


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TriggerSource(str, Enum):
    WEBHOOK = "webhook"
    RECONCILIATION = "reconciliation"
    STARTUP = "startup"


@dataclass
class RebuildJob:
    repo_name: str
    triggered_by: TriggerSource
    status: JobStatus = JobStatus.QUEUED
    enqueued_at: float = field(default_factory=time.monotonic)
    started_at: float | None = None
    completed_at: float | None = None
    error: str | None = None


class RebuildQueue:
    """asyncio.Queue-backed rebuild manager with deduplication and rate limiting.

    Guarantees:
    - At most one QUEUED job per repo_name at any time.
    - At most one rebuild enqueued per repo per RATE_LIMIT_SECONDS window.
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[RebuildJob] = asyncio.Queue()
        self._queued_repos: set[str] = set()           # repos with a QUEUED job
        self._last_enqueue_time: dict[str, float] = {}  # repo → last enqueue timestamp

    def enqueue(self, repo_name: str, triggered_by: TriggerSource) -> bool:
        """Attempt to enqueue a rebuild for a repository.

        Returns True if the job was enqueued, False if it was deduplicated or rate-limited.
        """
        now = time.monotonic()

        # Deduplication: skip if already queued
        if repo_name in self._queued_repos:
            logger.info(
                "Rebuild already queued — skipping duplicate",
                extra={"repo": repo_name, "trigger": triggered_by},
            )
            return False

        # Rate limiting: skip if enqueued too recently
        last = self._last_enqueue_time.get(repo_name, 0.0)
        if now - last < RATE_LIMIT_SECONDS:
            remaining = RATE_LIMIT_SECONDS - (now - last)
            logger.info(
                "Rebuild rate-limited",
                extra={
                    "repo": repo_name,
                    "trigger": triggered_by,
                    "retry_in_seconds": round(remaining, 1),
                },
            )
            return False

        job = RebuildJob(repo_name=repo_name, triggered_by=triggered_by)
        self._queue.put_nowait(job)
        self._queued_repos.add(repo_name)
        self._last_enqueue_time[repo_name] = now
        logger.info(
            "Rebuild enqueued",
            extra={"repo": repo_name, "trigger": triggered_by},
        )
        return True

    async def get(self) -> RebuildJob:
        """Wait for and return the next job from the queue."""
        job = await self._queue.get()
        self._queued_repos.discard(job.repo_name)
        job.status = JobStatus.RUNNING
        job.started_at = time.monotonic()
        return job

    def task_done(self) -> None:
        """Signal that the last dequeued job has been processed."""
        self._queue.task_done()

    def qsize(self) -> int:
        """Return the number of jobs currently waiting in the queue."""
        return self._queue.qsize()

    def is_repo_queued(self, repo_name: str) -> bool:
        """Return True if a job for this repo is currently queued."""
        return repo_name in self._queued_repos

    async def run_worker(
        self,
        handler: Callable[[RebuildJob], Coroutine],
        stop_event: asyncio.Event,
    ) -> None:
        """Background worker coroutine that processes jobs until stop_event is set."""
        logger.info("Rebuild worker started")
        while not stop_event.is_set():
            try:
                job = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                self._queued_repos.discard(job.repo_name)
                job.status = JobStatus.RUNNING
                job.started_at = time.monotonic()
                try:
                    await handler(job)
                    job.status = JobStatus.COMPLETED
                    job.completed_at = time.monotonic()
                    logger.info(
                        "Rebuild completed",
                        extra={
                            "repo": job.repo_name,
                            "duration_s": round(job.completed_at - (job.started_at or 0), 2),
                        },
                    )
                except Exception as exc:
                    job.status = JobStatus.FAILED
                    job.error = str(exc)
                    job.completed_at = time.monotonic()
                    logger.error(
                        "Rebuild failed",
                        extra={"repo": job.repo_name, "error": str(exc)},
                    )
                finally:
                    self._queue.task_done()
            except asyncio.TimeoutError:
                continue
        logger.info("Rebuild worker stopped")
