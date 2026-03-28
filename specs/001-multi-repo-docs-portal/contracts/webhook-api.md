# Contract: Webhook Receiver API

**Feature**: `001-multi-repo-docs-portal`
**Date**: 2026-03-28
**Version**: 1.0

---

## Overview

The webhook-receiver service exposes an HTTP API that accepts push notification events from Git hosting providers (GitHub, GitLab). When a push event contains markdown file changes, the service enqueues a rebuild for the affected repository.

The API is designed to be registered as a webhook endpoint in the Git provider's repository settings.

---

## Endpoints

### POST /webhook/github/{repo_name}

Receives a GitHub push event for the named repository.

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `repo_name` | string | The portal's registered name for this repository (must match an entry in `repos.yaml`). |

**Required headers**:

| Header | Description |
|--------|-------------|
| `X-GitHub-Event` | Event type. Only `push` events trigger rebuilds; `ping` events are acknowledged with 200. |
| `X-Hub-Signature-256` | HMAC-SHA256 signature of the raw request body, prefixed with `sha256=`. Computed using the repo's registered webhook secret. |
| `X-GitHub-Delivery` | Unique event ID used for deduplication. |
| `Content-Type` | Must be `application/json`. |

**Request body**: Standard GitHub push event payload (JSON).

**Responses**:

| Status | Condition |
|--------|-----------|
| `200 OK` | Event received and acknowledged. Body: `{"status": "received", "rebuild_queued": true/false}` |
| `400 Bad Request` | Missing required headers or malformed JSON body. |
| `401 Unauthorized` | Signature validation failed. |
| `404 Not Found` | `repo_name` does not match any registered repository. |
| `422 Unprocessable Entity` | Event type is not `push` or `ping` (unsupported event types are silently acknowledged). |

**Behaviour**:
- The endpoint returns 200 immediately after signature validation — before any rebuild work begins.
- If the push event contains no `.md` file changes, `rebuild_queued` is `false` and no rebuild is triggered.
- If a rebuild for this `repo_name` is already queued, a new job is not added (deduplicated). `rebuild_queued` is `false`.

---

### POST /webhook/gitlab/{repo_name}

Receives a GitLab push event for the named repository.

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `repo_name` | string | The portal's registered name for this repository. |

**Required headers**:

| Header | Description |
|--------|-------------|
| `X-Gitlab-Event` | Event type. Only `Push Hook` triggers rebuilds. |
| `X-Gitlab-Token` | The repo's registered webhook secret. Compared using constant-time comparison. |
| `Content-Type` | Must be `application/json`. |

**Request body**: Standard GitLab push event payload (JSON).

**Responses**: Same status codes and behaviour as the GitHub endpoint above.

---

### GET /health

Liveness and readiness probe endpoint for Kubernetes.

**Response `200 OK`**:
```json
{
  "status": "healthy",
  "repos_registered": 3,
  "last_build": "2026-03-28T14:32:00Z",
  "queue_depth": 0
}
```

---

### GET /status

Provides a summary of the portal's current sync and build state. Intended for operator diagnostics.

**Response `200 OK`**:
```json
{
  "repos": {
    "platform": {
      "last_indexed_commit": "a3f1c2d9e...",
      "last_build_time": "2026-03-28T14:32:00Z",
      "status": "synced"
    },
    "sdk": {
      "last_indexed_commit": "b8d4e5f2a...",
      "last_build_time": "2026-03-28T09:15:00Z",
      "status": "synced"
    }
  },
  "queue": {
    "depth": 0,
    "running": null
  }
}
```

---

## Security Model

### Signature Validation (GitHub)

1. Read the raw request body bytes (before JSON parsing).
2. Compute `HMAC-SHA256(key=webhook_secret, message=body_bytes)`.
3. Compare the result (hex-encoded, prefixed with `sha256=`) against the `X-Hub-Signature-256` header using a constant-time comparison function.
4. Reject with `401` if they do not match or if the header is absent.

### Token Validation (GitLab)

1. Read the `X-Gitlab-Token` header.
2. Compare it against the repo's registered secret using a constant-time comparison function.
3. Reject with `401` if they do not match or if the header is absent.

### Rate Limiting

- Maximum 1 rebuild enqueue per repo per 60 seconds.
- Excess webhook events within this window are acknowledged with `200` but `rebuild_queued: false`.

### Input Sanitisation

- `repo_name` path parameter is validated against the `^[a-z0-9-]+$` pattern before any file system or git operations.
- All file paths from webhook payloads are validated to be within the repo root (no `..` traversal).

---

## Webhook Registration Guide

To register the portal as a webhook endpoint for a GitHub repository:

1. Navigate to the repository → Settings → Webhooks → Add webhook.
2. Set **Payload URL** to: `https://{portal-domain}/webhook/github/{repo-name}`
3. Set **Content type** to: `application/json`
4. Set **Secret** to the value of `WEBHOOK_SECRET_{REPO_NAME_UPPER}` configured in the portal.
5. Select **Just the push event**.
6. Enable the webhook.

For GitLab:
1. Navigate to the repository → Settings → Webhooks.
2. Set **URL** to: `https://{portal-domain}/webhook/gitlab/{repo-name}`
3. Set **Secret token** to the repo's webhook secret.
4. Check **Push events** only.
5. Save changes.

---

## Change Log

| Version | Date | Change |
|---------|------|--------|
| 1.0 | 2026-03-28 | Initial contract definition |
