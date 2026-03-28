# Implementation Plan: Multi-Repo Documentation Portal

**Branch**: `001-multi-repo-docs-portal` | **Date**: 2026-03-28 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/001-multi-repo-docs-portal/spec.md`

## Summary

Build a documentation portal that aggregates markdown content from multiple remote Git repositories, auto-categorises documents (Speckit hierarchy, Project Docs, General), rebuilds the site near-real-time on webhook-triggered changes, and exposes a global search UI with per-result repo attribution. The portal uses MkDocs with the Material theme for a polished visual experience and deploys as two containerised services on Kubernetes (webhook-receiver and site-server) sharing a PersistentVolume.

## Technical Context

**Language/Version**: Python 3.11
**Primary Dependencies**: MkDocs, mkdocs-material, mkdocs-awesome-pages-plugin, FastAPI, uvicorn, GitPython
**Storage**: PersistentVolume (shared between builder and site-server for atomic site swap); YAML files (repo registry, portal state)
**Testing**: pytest (unit + integration)
**Target Platform**: Kubernetes (Linux containers); local development via Docker Compose
**Project Type**: Web service + background agent
**Performance Goals**: Content changes reflected within 60 seconds of push event; search results returned under 2 seconds for up to 20 repos × 500 documents
**Constraints**: Webhook endpoint publicly reachable for Git host delivery; portal publicly accessible (v1); architecture must not preclude adding network-level access restriction in v2
**Scale/Scope**: 1–20 repos, up to 500 documents per repo (initial deployment)

## Constitution Check

The project constitution template has not yet been filled in for this project. No gates are currently enforced. This section should be revisited once the constitution is configured via `/speckit.constitution`.

*Recommendation*: After the constitution is configured, re-run a constitution check before beginning implementation.

## Project Structure

### Documentation (this feature)

```text
specs/001-multi-repo-docs-portal/
├── plan.md              ✅ This file
├── research.md          ✅ Phase 0 output
├── data-model.md        ✅ Phase 1 output
├── quickstart.md        ✅ Phase 1 output
├── contracts/
│   └── webhook-api.md   ✅ Phase 1 output
└── tasks.md             (Phase 2 — /speckit.tasks command)
```

### Source Code (repository root)

```text
src/
├── webhook/             # FastAPI service: receives Git webhooks, validates signatures, enqueues rebuilds
│   ├── main.py          # App entry point, route definitions
│   ├── handlers.py      # GitHub and GitLab event handlers
│   ├── security.py      # HMAC-SHA256 and token validation
│   └── queue.py         # asyncio.Queue rebuild job manager (deduplication, rate limiting)
├── categoriser/         # Classifies markdown files into portal categories
│   ├── classifier.py    # Rule-based classification (Speckit, Project Docs, General)
│   ├── pages_gen.py     # Generates .pages descriptor files for mkdocs-awesome-pages-plugin
│   └── rules.py         # Classification pattern definitions
├── builder/             # Orchestrates git sync and MkDocs builds
│   ├── sync.py          # git clone/pull per registered repo
│   ├── build.py         # mkdocs build invocation + atomic symlink swap
│   ├── reconciler.py    # Hourly sweep: detect missed events via commit hash comparison
│   └── state.py         # Read/write portal state file (last indexed commit per repo)
└── config/              # Configuration models
    ├── models.py         # Pydantic models for repos.yaml schema
    └── loader.py         # Loads and validates repos.yaml, resolves env vars for secrets

overrides/               # MkDocs Material theme customisations (HTML partials, CSS)
docs/
└── .meta/               # Portal-level static pages (home, about) — not from any repo

deploy/
└── k8s/
    ├── webhook-deployment.yaml   # webhook-receiver Deployment
    ├── serve-deployment.yaml     # nginx site-server Deployment
    ├── pvc.yaml                  # PersistentVolumeClaim (shared site volume)
    ├── services.yaml             # ClusterIP + LoadBalancer/Ingress services
    ├── ingress.yaml              # Ingress rules for portal and webhook endpoints
    ├── configmap.yaml            # repos.yaml as a ConfigMap
    └── secrets.yaml              # Template (real secrets applied via kubectl)

tests/
├── unit/
│   ├── test_classifier.py        # Classification rule tests (all patterns + edge cases)
│   ├── test_security.py          # HMAC validation, token validation tests
│   └── test_config.py            # repos.yaml loading and validation tests
└── integration/
    ├── test_webhook_flow.py      # Full webhook → rebuild → content visible flow
    └── test_reconciler.py        # Missed event recovery via reconciliation sweep

mkdocs.yml               # MkDocs config (Material theme, plugins, no hardcoded nav)
repos.yaml               # Repository registry (operator-managed)
requirements.txt
Dockerfile
docker-compose.yml       # Local development environment
```

**Structure Decision**: Web service architecture with two independently deployable components (webhook-receiver + site-server). Source code is structured by concern (webhook, categoriser, builder, config) rather than by layer. K8s manifests live alongside source in `deploy/k8s/`.

## Complexity Tracking

No constitution violations to justify at this time.

---

## Implementation Phases

### Phase 1: Core Pipeline (Repo sync → Categorise → Build → Serve)

Deliverables:
- `src/config/` — Repository registry loader (reads `repos.yaml`, validates schema, resolves webhook secrets from env)
- `src/builder/sync.py` — Clones/pulls all registered repos into a working directory
- `src/categoriser/classifier.py` + `rules.py` — Classifies each `.md` file into Category + sub-category
- `src/categoriser/pages_gen.py` — Generates `.pages` descriptor files for mkdocs-awesome-pages-plugin
- `src/builder/build.py` — Runs `mkdocs build`, performs atomic symlink swap to update `/site/current`
- `mkdocs.yml` — Material theme config with navigation features, built-in search, no hardcoded nav
- `overrides/` — Initial theme customisations (custom CSS for branding, repo attribution in search results)
- Unit tests for classifier and config loader

**Acceptance**: Running `python -m src.builder.sync --all && mkdocs build` produces a browsable static site with correct sidebar hierarchy for at least one test repository.

---

### Phase 2: Webhook Receiver Service

Deliverables:
- `src/webhook/security.py` — HMAC-SHA256 (GitHub) and token (GitLab) validation
- `src/webhook/handlers.py` — GitHub and GitLab push event handlers; parses changed files, filters `.md` changes
- `src/webhook/queue.py` — asyncio.Queue with deduplication and per-repo rate limiting (max 1 rebuild/60s)
- `src/webhook/main.py` — FastAPI app with `/webhook/github/{repo_name}`, `/webhook/gitlab/{repo_name}`, `/health`, `/status` routes
- Integration test: full webhook → rebuild → content visible flow

**Acceptance**: Sending a simulated GitHub webhook push event with an `.md` file change causes the portal content to update within 60 seconds.

---

### Phase 3: Reconciliation and Reliability

Deliverables:
- `src/builder/state.py` — Reads/writes portal state file (last indexed commit per repo)
- `src/builder/reconciler.py` — Hourly background task comparing HEAD commit hashes against last-indexed state; triggers rebuilds for drift
- Edge case handling: repo unavailable (log warning, skip rebuild, retry on next event); duplicate filenames across repos (namespace URLs by repo name); large files (skip files > configurable size limit, log warning)
- Integration test for reconciliation sweep

**Acceptance**: After manually advancing a repo's HEAD (bypassing webhook), the reconciler detects the drift within 60 minutes and triggers a rebuild.

---

### Phase 4: Kubernetes Deployment

Deliverables:
- `Dockerfile` — Multi-stage build: builder image (Python + MkDocs) and server image (nginx)
- `docker-compose.yml` — Local development environment mirroring K8s topology
- `deploy/k8s/` — All manifests (Deployments, PVC, Services, Ingress, ConfigMap, Secrets template)
- K8s liveness/readiness probes wired to `/health` endpoint
- ConfigMap watch: webhook-receiver detects `repos.yaml` ConfigMap changes and reloads without restart

**Acceptance**: Portal deploys cleanly to a Kubernetes cluster; `kubectl rollout status` shows all pods healthy; end-to-end webhook → content-visible flow works in-cluster.

---

### Phase 5: Visual Polish and Search Attribution

Deliverables:
- `overrides/` — Custom Material theme overrides: portal branding, colour scheme, typography
- Search result customisation: each result displays source repo name as a badge/prefix
- Breadcrumb trail showing repo → category → document path on every page
- Responsive layout validation (768px–1920px)
- Stakeholder design review artefact (screenshots / live demo)

**Acceptance**: 80%+ stakeholders rate the design "professional" or "impressive"; layout verified on desktop (1440px) and tablet (768px) without horizontal scrolling.
