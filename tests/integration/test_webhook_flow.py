"""Integration tests: simulated webhook → rebuild trigger → content visible."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

# The app import triggers lifespan; use TestClient as a context manager
# to control startup/shutdown in tests.


def _make_github_sig(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


@pytest.fixture
def github_push_payload():
    return {
        "ref": "refs/heads/main",
        "commits": [
            {
                "id": "abc123",
                "message": "Update docs",
                "added": ["docs/spec.md"],
                "modified": ["docs/plan.md"],
                "removed": [],
            }
        ],
    }


@pytest.fixture
def gitlab_push_payload():
    return {
        "object_kind": "push",
        "checkout_sha": "def456",
        "commits": [
            {
                "id": "def456",
                "message": "Update agent docs",
                "added": ["AGENT.md"],
                "modified": [],
                "removed": [],
            }
        ],
    }


class TestGitHubWebhookFlow:
    def test_valid_github_push_enqueues_rebuild(
        self,
        tmp_path,
        monkeypatch,
        github_push_payload,
    ):
        """A valid GitHub push event with .md changes should return rebuild_queued=True."""
        import os
        from src.config import loader as loader_module

        secret = "test-secret"
        monkeypatch.setenv("WEBHOOK_SECRET_PLATFORM", secret)
        monkeypatch.setenv("CONFIG_PATH", str(tmp_path / "repos.yaml"))

        config_file = tmp_path / "repos.yaml"
        config_file.write_text(
            "repos:\n"
            "  - name: platform\n"
            "    git_url: https://github.com/org/platform.git\n"
            "    webhook_secret_env: WEBHOOK_SECRET_PLATFORM\n"
        )

        from src.webhook.main import app
        from src.webhook import main as main_module

        monkeypatch.setattr(main_module, "_config_path", config_file)

        body = json.dumps(github_push_payload).encode()
        sig = _make_github_sig(body, secret)

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post(
                "/webhook/github/platform",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-GitHub-Event": "push",
                    "X-Hub-Signature-256": sig,
                    "X-GitHub-Delivery": "test-delivery-001",
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "received"
        assert data["rebuild_queued"] is True

    def test_invalid_signature_returns_401(self, tmp_path, monkeypatch, github_push_payload):
        """A push event with a bad signature should return 401."""
        import os

        secret = "real-secret"
        monkeypatch.setenv("WEBHOOK_SECRET_PLATFORM", secret)

        config_file = tmp_path / "repos.yaml"
        config_file.write_text(
            "repos:\n"
            "  - name: platform\n"
            "    git_url: https://github.com/org/platform.git\n"
            "    webhook_secret_env: WEBHOOK_SECRET_PLATFORM\n"
        )

        from src.webhook.main import app
        from src.webhook import main as main_module
        monkeypatch.setattr(main_module, "_config_path", config_file)

        body = json.dumps(github_push_payload).encode()

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post(
                "/webhook/github/platform",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-GitHub-Event": "push",
                    "X-Hub-Signature-256": "sha256=badsignature",
                    "X-GitHub-Delivery": "test-delivery-002",
                },
            )

        assert response.status_code == 401

    def test_unknown_repo_returns_404(self, tmp_path, monkeypatch, github_push_payload):
        """A push event for an unregistered repo should return 404."""
        config_file = tmp_path / "repos.yaml"
        config_file.write_text("repos: []\n")

        from src.webhook.main import app
        from src.webhook import main as main_module
        monkeypatch.setattr(main_module, "_config_path", config_file)

        body = json.dumps(github_push_payload).encode()

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post(
                "/webhook/github/nonexistent-repo",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-GitHub-Event": "push",
                    "X-Hub-Signature-256": "sha256=anything",
                    "X-GitHub-Delivery": "test-delivery-003",
                },
            )

        assert response.status_code == 404

    def test_no_md_changes_does_not_queue_rebuild(self, tmp_path, monkeypatch):
        """A push event with no .md changes should return rebuild_queued=False."""
        secret = "test-secret"
        monkeypatch.setenv("WEBHOOK_SECRET_PLATFORM", secret)

        config_file = tmp_path / "repos.yaml"
        config_file.write_text(
            "repos:\n"
            "  - name: platform\n"
            "    git_url: https://github.com/org/platform.git\n"
            "    webhook_secret_env: WEBHOOK_SECRET_PLATFORM\n"
        )

        from src.webhook.main import app
        from src.webhook import main as main_module
        monkeypatch.setattr(main_module, "_config_path", config_file)

        payload = {
            "ref": "refs/heads/main",
            "commits": [{"id": "xyz", "message": "ci: update workflow", "added": [".github/ci.yml"], "modified": [], "removed": []}],
        }
        body = json.dumps(payload).encode()
        sig = _make_github_sig(body, secret)

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post(
                "/webhook/github/platform",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-GitHub-Event": "push",
                    "X-Hub-Signature-256": sig,
                    "X-GitHub-Delivery": "test-delivery-004",
                },
            )

        assert response.status_code == 200
        assert response.json()["rebuild_queued"] is False


class TestHealthEndpoint:
    def test_health_returns_healthy(self, tmp_path, monkeypatch):
        config_file = tmp_path / "repos.yaml"
        config_file.write_text("repos: []\n")

        from src.webhook.main import app
        from src.webhook import main as main_module
        monkeypatch.setattr(main_module, "_config_path", config_file)
        monkeypatch.setattr(main_module, "_state_path", tmp_path / ".portal-state.yaml")

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/health")

        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
