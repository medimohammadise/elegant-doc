# Data Model: Multi-Repo Documentation Portal

**Phase**: 1 — Design
**Feature**: `001-multi-repo-docs-portal`
**Date**: 2026-03-28

---

## Overview

The portal's persistent state is minimal — the canonical source of truth for content is the registered Git repositories themselves. The portal maintains only the state required to coordinate webhook handling, incremental rebuilds, and categorisation.

All state is stored either in a YAML configuration file (operator-managed, ConfigMap-backed in K8s) or in a lightweight local state file (runtime-managed, PVC-backed).

---

## Entities

### Repository

Represents a registered Git repository that the portal monitors.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Unique display name shown in the portal sidebar and search results. Slug-safe (lowercase, hyphens). |
| `git_url` | string | yes | Remote Git URL (HTTPS or SSH). Used for `git clone` / `git pull`. |
| `docs_path` | string | no | Path within the repo where markdown files live. Defaults to repo root (`.`). |
| `webhook_secret_env` | string | yes | Name of the environment variable holding this repo's webhook signing secret. Secrets are never stored in config. |
| `default_branch` | string | no | Branch to track. Defaults to `main`. |
| `enabled` | boolean | no | Whether the repo is actively monitored. Defaults to `true`. |

**Validation rules**:
- `name` must be unique across all registered repositories.
- `name` may contain only lowercase letters, digits, and hyphens.
- `git_url` must be a valid URL or SSH Git address.
- `docs_path` must not contain `..` path traversal sequences.

**Example (repos.yaml)**:
```yaml
repos:
  - name: platform
    git_url: https://github.com/org/platform.git
    docs_path: docs
    webhook_secret_env: WEBHOOK_SECRET_PLATFORM
    default_branch: main

  - name: sdk
    git_url: https://github.com/org/sdk.git
    docs_path: .
    webhook_secret_env: WEBHOOK_SECRET_SDK
    default_branch: main
```

---

### Document

Represents a single markdown file discovered within a registered repository. Documents are derived entities — they are computed from the file system after a repo sync and are not stored persistently (they are regenerated on every build).

| Field | Type | Description |
|-------|------|-------------|
| `repo_name` | string | Name of the source repository (foreign key to Repository.name). |
| `file_path` | string | Path to the file relative to the repo's `docs_path`. |
| `title` | string | Display title, derived from the first H1 heading in the file, or the filename if no H1 exists. |
| `category` | enum | Top-level category: `SPECKIT`, `PROJECT_DOCS`, or `GENERAL`. |
| `sub_category` | enum or null | Speckit sub-category: `SPECIFICATION`, `PLAN`, `TASKS`, `IMPLEMENTATION`. Null for non-Speckit documents. |
| `last_modified` | ISO 8601 datetime | Timestamp of the last Git commit that touched this file. |
| `url_path` | string | Portal URL path: `/{repo_name}/{category}/{slug}`. |

---

### Category (Enumeration)

Fixed set of document categories. The categoriser maps each markdown file to exactly one top-level category and, where applicable, one sub-category.

**Top-level categories**:

| Value | Display Name | Description |
|-------|-------------|-------------|
| `SPECKIT` | Speckit | Documents matching Speckit workflow naming patterns. Always has a sub-category. |
| `PROJECT_DOCS` | Project Docs | Governance and project-level documents matching well-known filenames. |
| `GENERAL` | General | All other markdown files not matching any pattern above. |

**Speckit sub-categories** (ordered in sidebar):

| Value | Display Name | Classification rule |
|-------|-------------|-------------------|
| `SPECIFICATION` | Specification | Filename contains `spec` (case-insensitive) |
| `PLAN` | Plan | Filename contains `plan` (case-insensitive) |
| `TASKS` | Tasks | Filename contains `task` (case-insensitive) |
| `IMPLEMENTATION` | Implementation | Filename contains `implement` (case-insensitive) |

**Project Docs classification rules** (case-insensitive exact filename match):
- `AGENT.md`
- `CONSTITUTION.md`
- `CONTRIBUTING.md`
- `README.md`

**Priority**: Classification rules are applied in the order listed above. A file matching a Speckit pattern is never reclassified as Project Docs.

---

### Change Event

Represents a webhook event received from a Git host. Used internally to decide whether a rebuild is needed and which repos are affected.

| Field | Type | Description |
|-------|------|-------------|
| `event_id` | string | Unique ID from the Git provider (e.g., `X-GitHub-Delivery` header value). Used for deduplication. |
| `repo_name` | string | The portal's registered name for the repository (mapped from webhook payload). |
| `event_type` | enum | `PUSH` (content change), `PING` (connectivity check — no rebuild needed). |
| `changed_files` | string[] | List of affected file paths from the push event. Only `.md` files trigger a rebuild. |
| `received_at` | ISO 8601 datetime | Timestamp when the webhook was received. |
| `rebuild_triggered` | boolean | Whether this event caused a rebuild to be enqueued. |

---

### Rebuild Job (Runtime State)

Represents the state of a queued or in-progress rebuild. Held in memory by the webhook-receiver service; not persisted to disk.

| Field | Type | Description |
|-------|------|-------------|
| `repo_name` | string | Repository that triggered this rebuild. `__all__` for full rebuild on startup. |
| `triggered_by` | enum | `WEBHOOK`, `RECONCILIATION`, `STARTUP`. |
| `status` | enum | `QUEUED`, `RUNNING`, `COMPLETED`, `FAILED`. |
| `enqueued_at` | datetime | When the job was added to the queue. |
| `started_at` | datetime or null | When the builder began processing. |
| `completed_at` | datetime or null | When the builder finished (success or failure). |
| `error` | string or null | Error message if status is `FAILED`. |

**Deduplication rule**: If a `QUEUED` job already exists for a given `repo_name`, a new webhook event for the same repo does not add a second job. The existing queued job will pick up the latest commits when it runs.

---

### Portal State File

A lightweight YAML file persisted to the shared PVC. Tracks the last-indexed commit hash per repo and the timestamp of the last successful build. Used by the reconciliation sweep to detect missed webhook events.

| Field | Type | Description |
|-------|------|-------------|
| `repos` | map | Keyed by `repo_name`. |
| `repos[name].last_indexed_commit` | string | SHA of the last commit successfully built into the portal. |
| `repos[name].last_build_time` | ISO 8601 datetime | Timestamp of the last successful build for this repo. |
| `last_full_build` | ISO 8601 datetime | Timestamp of the last successful full portal build. |

**Example**:
```yaml
last_full_build: "2026-03-28T14:32:00Z"
repos:
  platform:
    last_indexed_commit: "a3f1c2d9e..."
    last_build_time: "2026-03-28T14:32:00Z"
  sdk:
    last_indexed_commit: "b8d4e5f2a..."
    last_build_time: "2026-03-28T09:15:00Z"
```

---

## State Transitions

### Repository Lifecycle

```
UNREGISTERED
    │  (added to repos.yaml)
    ▼
REGISTERED ──────────────────── (removed from repos.yaml) ──► UNREGISTERED
    │                                                             (content removed from portal)
    │  (initial clone + build)
    ▼
SYNCED ──► (webhook / reconciliation) ──► SYNCING ──► SYNCED
                                                │
                                                └──► SYNC_FAILED (retried on next event)
```

### Rebuild Job Lifecycle

```
QUEUED ──► RUNNING ──► COMPLETED
                 │
                 └──► FAILED ──► (retried once after 30-second delay)
```

---

## Configuration Schema Summary

The operator interacts with the system through two files:

**`repos.yaml`** (managed via ConfigMap in K8s):
- Defines which repositories to monitor
- Controls display names, docs paths, and branch tracking

**Kubernetes Secrets** (one per repo):
- `WEBHOOK_SECRET_{REPO_NAME_UPPER}` — signing secret for validating incoming webhooks from that repo's Git host

No database is required. All document metadata is derived at build time from the file system and Git history.
