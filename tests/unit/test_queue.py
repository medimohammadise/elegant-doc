"""Unit tests for the rebuild queue manager."""

import asyncio
import time

import pytest

from src.webhook.queue import JobStatus, RebuildQueue, TriggerSource, RATE_LIMIT_SECONDS


@pytest.fixture
def queue():
    return RebuildQueue()


class TestDeduplication:
    def test_enqueue_new_repo_returns_true(self, queue: RebuildQueue):
        assert queue.enqueue("repo-a", TriggerSource.WEBHOOK) is True

    def test_duplicate_enqueue_returns_false(self, queue: RebuildQueue):
        queue.enqueue("repo-a", TriggerSource.WEBHOOK)
        assert queue.enqueue("repo-a", TriggerSource.WEBHOOK) is False

    def test_different_repos_both_enqueued(self, queue: RebuildQueue):
        assert queue.enqueue("repo-a", TriggerSource.WEBHOOK) is True
        assert queue.enqueue("repo-b", TriggerSource.WEBHOOK) is True
        assert queue.qsize() == 2

    def test_is_repo_queued(self, queue: RebuildQueue):
        queue.enqueue("repo-a", TriggerSource.WEBHOOK)
        assert queue.is_repo_queued("repo-a") is True
        assert queue.is_repo_queued("repo-b") is False


class TestRateLimiting:
    def test_second_enqueue_within_window_rate_limited(self, queue: RebuildQueue, monkeypatch):
        # First enqueue succeeds
        queue.enqueue("repo-a", TriggerSource.WEBHOOK)

        # Simulate job being consumed so repo is no longer "queued"
        # but the rate limit window is still active
        queue._queued_repos.discard("repo-a")

        # Immediately re-enqueue — should be rate-limited
        result = queue.enqueue("repo-a", TriggerSource.WEBHOOK)
        assert result is False

    def test_enqueue_after_window_succeeds(self, queue: RebuildQueue, monkeypatch):
        # Manually set last enqueue time to well before the rate limit window
        queue._last_enqueue_time["repo-a"] = time.monotonic() - RATE_LIMIT_SECONDS - 1
        result = queue.enqueue("repo-a", TriggerSource.WEBHOOK)
        assert result is True


class TestWorker:
    @pytest.mark.asyncio
    async def test_worker_processes_job(self):
        queue = RebuildQueue()
        processed: list[str] = []

        async def handler(job):
            processed.append(job.repo_name)

        stop_event = asyncio.Event()
        queue.enqueue("repo-a", TriggerSource.STARTUP)

        worker_task = asyncio.create_task(queue.run_worker(handler, stop_event))
        await asyncio.sleep(0.1)
        stop_event.set()
        await worker_task

        assert "repo-a" in processed

    @pytest.mark.asyncio
    async def test_worker_handles_handler_exception(self):
        queue = RebuildQueue()
        stop_event = asyncio.Event()

        async def failing_handler(job):
            raise RuntimeError("build failed")

        queue.enqueue("repo-a", TriggerSource.WEBHOOK)
        worker_task = asyncio.create_task(queue.run_worker(failing_handler, stop_event))
        await asyncio.sleep(0.1)
        stop_event.set()
        await worker_task
        # Worker should not crash despite the handler exception
