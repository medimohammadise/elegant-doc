"""GitHub and GitLab webhook push event handlers."""

from __future__ import annotations

from dataclasses import dataclass

from src.config.logging_config import WebhookError, get_logger

logger = get_logger(__name__)


@dataclass
class PushEvent:
    """Normalised push event, provider-agnostic."""

    repo_name: str        # portal's registered name (from URL path)
    event_id: str         # provider's unique delivery ID
    changed_md_files: list[str]  # .md file paths that changed


# ---------------------------------------------------------------------------
# GitHub
# ---------------------------------------------------------------------------

def parse_github_push(repo_name: str, event_type: str, delivery_id: str, payload: dict) -> PushEvent:
    """Parse a GitHub webhook payload into a normalised PushEvent.

    Raises:
        WebhookError: If the event type is not 'push'.
    """
    if event_type == "ping":
        # GitHub sends a ping on initial webhook registration — acknowledge silently
        logger.info("GitHub ping received", extra={"repo": repo_name})
        return PushEvent(repo_name=repo_name, event_id=delivery_id, changed_md_files=[])

    if event_type != "push":
        raise WebhookError(
            f"Unsupported GitHub event type '{event_type}' for repo '{repo_name}'"
        )

    changed_md = _extract_changed_md_github(payload)
    logger.info(
        "GitHub push event parsed",
        extra={
            "repo": repo_name,
            "event_id": delivery_id,
            "changed_md_files": len(changed_md),
        },
    )
    return PushEvent(
        repo_name=repo_name,
        event_id=delivery_id,
        changed_md_files=changed_md,
    )


def _extract_changed_md_github(payload: dict) -> list[str]:
    """Extract added, modified, and removed .md file paths from a GitHub push payload."""
    changed: set[str] = set()
    for commit in payload.get("commits", []):
        for key in ("added", "modified", "removed"):
            for path in commit.get(key, []):
                if path.lower().endswith(".md"):
                    changed.add(path)
    return sorted(changed)


# ---------------------------------------------------------------------------
# GitLab
# ---------------------------------------------------------------------------

def parse_gitlab_push(repo_name: str, event_type: str, payload: dict) -> PushEvent:
    """Parse a GitLab webhook payload into a normalised PushEvent.

    Raises:
        WebhookError: If the event type is not 'Push Hook'.
    """
    if event_type != "Push Hook":
        raise WebhookError(
            f"Unsupported GitLab event type '{event_type}' for repo '{repo_name}'"
        )

    event_id = str(payload.get("checkout_sha", "unknown"))
    changed_md = _extract_changed_md_gitlab(payload)
    logger.info(
        "GitLab push event parsed",
        extra={
            "repo": repo_name,
            "event_id": event_id,
            "changed_md_files": len(changed_md),
        },
    )
    return PushEvent(
        repo_name=repo_name,
        event_id=event_id,
        changed_md_files=changed_md,
    )


def _extract_changed_md_gitlab(payload: dict) -> list[str]:
    """Extract added, modified, and removed .md file paths from a GitLab push payload."""
    changed: set[str] = set()
    for commit in payload.get("commits", []):
        for key in ("added", "modified", "removed"):
            for path in commit.get(key, []):
                if path.lower().endswith(".md"):
                    changed.add(path)
    return sorted(changed)
