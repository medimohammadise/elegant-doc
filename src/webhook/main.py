"""FastAPI webhook receiver service — entry point."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request, Response

from src.builder.build import build_portal
from src.builder.reconciler import reconcile_all
from src.builder.state import load_state, mark_repo_failed, mark_repo_synced
from src.builder.sync import get_head_commit, sync_all_repos, sync_repo
from src.config.loader import ConfigLoadError, MissingSecretError, get_webhook_secret, load_config
from src.config.logging_config import SyncError, WebhookError, configure_logging, get_logger
from src.webhook.handlers import parse_github_push, parse_gitlab_push
from src.webhook.queue import RebuildJob, RebuildQueue, TriggerSource

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Global singletons (initialised at startup)
# ---------------------------------------------------------------------------

_queue: RebuildQueue | None = None
_stop_event: asyncio.Event | None = None
_config_path = Path(os.environ.get("CONFIG_PATH", "repos.yaml"))
_work_dir = Path(os.environ.get("WORK_DIR", ".repos"))
_site_dir = Path(os.environ.get("SITE_DIR", "site"))
_state_path = Path(os.environ.get("STATE_PATH", ".portal-state.yaml"))


def get_queue() -> RebuildQueue:
    assert _queue is not None, "App not initialised"
    return _queue


# ---------------------------------------------------------------------------
# Rebuild handler (called by the worker for each job)
# ---------------------------------------------------------------------------

async def _handle_rebuild(job: RebuildJob) -> None:
    """Sync the affected repo(s) and rebuild the portal site."""
    loop = asyncio.get_event_loop()
    try:
        config = load_config(_config_path)
    except (ConfigLoadError, MissingSecretError) as exc:
        logger.error("Cannot reload config during rebuild", extra={"error": str(exc)})
        return

    state = load_state(_state_path)

    # Determine which repos to sync
    if job.repo_name == "__all__":
        repos_to_sync = config.enabled_repos()
    else:
        repo = config.get_repo(job.repo_name)
        repos_to_sync = [repo] if repo and repo.enabled else []

    if not repos_to_sync:
        logger.warning("No repos to sync for job", extra={"repo": job.repo_name})
        return

    # Sync repos (blocking git operations run in a thread pool)
    results = await loop.run_in_executor(None, sync_all_repos, repos_to_sync, _work_dir)
    for repo_name, result in results.items():
        if isinstance(result, Exception):
            mark_repo_failed(repo_name, state, _state_path)
        else:
            commit = get_head_commit(result)
            if commit:
                mark_repo_synced(repo_name, commit, state, _state_path)

    # Rebuild portal
    await loop.run_in_executor(None, build_portal, config, _work_dir, _site_dir, _state_path)


# ---------------------------------------------------------------------------
# Application lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _queue, _stop_event
    configure_logging()
    _queue = RebuildQueue()
    _stop_event = asyncio.Event()

    # Enqueue a full build on startup
    _queue.enqueue("__all__", TriggerSource.STARTUP)

    # Start background rebuild worker
    worker = asyncio.create_task(_queue.run_worker(_handle_rebuild, _stop_event))

    # Start hourly reconciliation task
    async def _reconcile_loop():
        while not _stop_event.is_set():
            try:
                await asyncio.sleep(3600)
                await _run_reconciliation()
            except asyncio.CancelledError:
                break

    reconciler = asyncio.create_task(_reconcile_loop())

    logger.info("Elegant Docs webhook receiver started")
    yield

    _stop_event.set()
    reconciler.cancel()
    await asyncio.gather(worker, reconciler, return_exceptions=True)
    logger.info("Elegant Docs webhook receiver stopped")


async def _run_reconciliation() -> None:
    """Detect repos whose HEAD has drifted from the last indexed commit and rebuild."""
    try:
        config = load_config(_config_path)
    except (ConfigLoadError, MissingSecretError) as exc:
        logger.error("Reconciliation skipped — config error", extra={"error": str(exc)})
        return
    state = load_state(_state_path)
    queue = get_queue()

    loop = asyncio.get_event_loop()
    drifted = await loop.run_in_executor(
        None, reconcile_all, config.enabled_repos(), _work_dir, state
    )
    for repo_name in drifted:
        queue.enqueue(repo_name, TriggerSource.RECONCILIATION)


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(title="Elegant Docs — Webhook Receiver", lifespan=lifespan)


@app.post("/webhook/github/{repo_name}", status_code=200)
async def github_webhook(
    repo_name: str,
    request: Request,
    x_github_event: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
    x_github_delivery: str | None = Header(default=None),
):
    """Receive a GitHub push event and enqueue a rebuild."""
    from src.webhook.security import validate_github_signature

    try:
        config = load_config(_config_path)
    except (ConfigLoadError, MissingSecretError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    repo = config.get_repo(repo_name)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_name}' not registered")

    body = await request.body()
    secret = get_webhook_secret(repo)

    try:
        validate_github_signature(body, x_hub_signature_256, secret)
    except WebhookError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    delivery_id = x_github_delivery or "unknown"
    event_type = x_github_event or "push"

    try:
        payload = await request.json()
        event = parse_github_push(repo_name, event_type, delivery_id, payload)
    except WebhookError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    rebuild_queued = False
    if event.changed_md_files:
        rebuild_queued = get_queue().enqueue(repo_name, TriggerSource.WEBHOOK)

    return {"status": "received", "rebuild_queued": rebuild_queued}


@app.post("/webhook/gitlab/{repo_name}", status_code=200)
async def gitlab_webhook(
    repo_name: str,
    request: Request,
    x_gitlab_event: str | None = Header(default=None),
    x_gitlab_token: str | None = Header(default=None),
):
    """Receive a GitLab push event and enqueue a rebuild."""
    from src.webhook.security import validate_gitlab_token

    try:
        config = load_config(_config_path)
    except (ConfigLoadError, MissingSecretError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    repo = config.get_repo(repo_name)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_name}' not registered")

    secret = get_webhook_secret(repo)

    try:
        validate_gitlab_token(x_gitlab_token, secret)
    except WebhookError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    event_type = x_gitlab_event or "Push Hook"

    try:
        payload = await request.json()
        event = parse_gitlab_push(repo_name, event_type, payload)
    except WebhookError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    rebuild_queued = False
    if event.changed_md_files:
        rebuild_queued = get_queue().enqueue(repo_name, TriggerSource.WEBHOOK)

    return {"status": "received", "rebuild_queued": rebuild_queued}


@app.get("/health")
async def health():
    """Kubernetes liveness and readiness probe."""
    from src.builder.state import load_state
    state = load_state(_state_path)
    queue = get_queue()

    last_build = (
        state.last_full_build.isoformat() if state.last_full_build else None
    )
    return {
        "status": "healthy",
        "queue_depth": queue.qsize(),
        "last_build": last_build,
    }


@app.get("/status")
async def status():
    """Operator diagnostics endpoint."""
    from src.builder.state import load_state
    state = load_state(_state_path)
    queue = get_queue()

    repos_status = {}
    for name, repo_state in state.repos.items():
        repos_status[name] = {
            "last_indexed_commit": repo_state.last_indexed_commit,
            "last_build_time": (
                repo_state.last_build_time.isoformat() if repo_state.last_build_time else None
            ),
            "status": repo_state.status,
        }

    return {
        "repos": repos_status,
        "queue": {
            "depth": queue.qsize(),
        },
    }
