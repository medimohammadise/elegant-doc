"""Unit tests for webhook signature and token validation."""

import hashlib
import hmac

import pytest

from src.webhook.security import validate_github_signature, validate_gitlab_token
from src.config.logging_config import WebhookError


SECRET = "super-secret-key"


def _make_github_sig(body: bytes, secret: str = SECRET) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class TestGitHubSignature:
    def test_valid_signature_passes(self):
        body = b'{"event": "push"}'
        sig = _make_github_sig(body)
        validate_github_signature(body, sig, SECRET)  # should not raise

    def test_tampered_body_rejected(self):
        body = b'{"event": "push"}'
        sig = _make_github_sig(body)
        tampered = b'{"event": "push", "extra": true}'
        with pytest.raises(WebhookError, match="Invalid"):
            validate_github_signature(tampered, sig, SECRET)

    def test_missing_header_rejected(self):
        with pytest.raises(WebhookError, match="Missing"):
            validate_github_signature(b"body", None, SECRET)

    def test_wrong_prefix_rejected(self):
        body = b"body"
        with pytest.raises(WebhookError, match="unexpected format"):
            validate_github_signature(body, "sha1=abc123", SECRET)

    def test_wrong_secret_rejected(self):
        body = b'{"event": "push"}'
        sig = _make_github_sig(body, secret="wrong-secret")
        with pytest.raises(WebhookError, match="Invalid"):
            validate_github_signature(body, sig, SECRET)

    def test_empty_body_valid_sig(self):
        body = b""
        sig = _make_github_sig(body)
        validate_github_signature(body, sig, SECRET)


class TestGitLabToken:
    def test_valid_token_passes(self):
        validate_gitlab_token(SECRET, SECRET)  # should not raise

    def test_missing_header_rejected(self):
        with pytest.raises(WebhookError, match="Missing"):
            validate_gitlab_token(None, SECRET)

    def test_wrong_token_rejected(self):
        with pytest.raises(WebhookError, match="Invalid"):
            validate_gitlab_token("wrong-token", SECRET)

    def test_empty_token_rejected(self):
        with pytest.raises(WebhookError, match="Invalid"):
            validate_gitlab_token("", SECRET)
