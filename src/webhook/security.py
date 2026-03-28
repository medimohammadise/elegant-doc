"""Webhook signature and token validation for GitHub and GitLab."""

from __future__ import annotations

import hashlib
import hmac

from src.config.logging_config import WebhookError, get_logger

logger = get_logger(__name__)


def validate_github_signature(
    body: bytes,
    signature_header: str | None,
    secret: str,
) -> None:
    """Validate a GitHub webhook payload using HMAC-SHA256.

    GitHub sends the signature as the value of the `X-Hub-Signature-256` header
    in the form `sha256=<hex_digest>`.

    Raises:
        WebhookError: If the signature is missing or does not match.
    """
    if not signature_header:
        raise WebhookError("Missing X-Hub-Signature-256 header")

    if not signature_header.startswith("sha256="):
        raise WebhookError("X-Hub-Signature-256 header has unexpected format")

    expected_digest = hmac.new(
        secret.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()
    expected = f"sha256={expected_digest}"
    received = signature_header

    # Constant-time comparison to prevent timing attacks
    if not hmac.compare_digest(expected.encode("utf-8"), received.encode("utf-8")):
        logger.warning("GitHub webhook signature validation failed")
        raise WebhookError("Invalid X-Hub-Signature-256 signature")


def validate_gitlab_token(
    token_header: str | None,
    secret: str,
) -> None:
    """Validate a GitLab webhook payload using the X-Gitlab-Token header.

    GitLab sends the configured secret token as-is in the `X-Gitlab-Token` header.

    Raises:
        WebhookError: If the token is missing or does not match.
    """
    if token_header is None:
        raise WebhookError("Missing X-Gitlab-Token header")
    if not token_header:
        raise WebhookError("Invalid X-Gitlab-Token")

    # Constant-time comparison
    if not hmac.compare_digest(
        secret.encode("utf-8"),
        token_header.encode("utf-8"),
    ):
        logger.warning("GitLab webhook token validation failed")
        raise WebhookError("Invalid X-Gitlab-Token")
