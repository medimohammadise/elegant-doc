# Elegant Docs

A self-updating, multi-repository documentation portal. Register Git repositories and the portal automatically detects changes, categorises markdown files, and rebuilds the site — no manual steps required.

Built on [MkDocs Material](https://squidfunk.github.io/mkdocs-material/) and designed to deploy on Kubernetes.

---

## How It Works

When a developer pushes to a registered repository, the Git host fires a webhook. The portal receives it, pulls the latest changes, classifies every markdown file into the right category, stages the content, and rebuilds the static site — all within 60 seconds. The live site is swapped atomically so readers never see a broken page.

---

## Architecture

```mermaid
graph TD
    subgraph Git Hosts
        GH[GitHub / GitLab]
    end

    subgraph Kubernetes Cluster
        subgraph webhook-receiver pod
            WH[Webhook Receiver\nFastAPI :8001]
            Q[Rebuild Queue\nasyncio.Queue]
            W[Background Worker]
            RECON[Reconciler\nhourly sweep]
        end

        subgraph Build Pipeline
            SYNC[Git Sync\ngit clone / pull]
            CAT[Categoriser\nclassify .md files]
            STAGE[Stager\ncopy to docs/]
            BUILD[MkDocs Builder\nmkdocs build]
            SWAP[Atomic Swap\nln -sfn site/current]
        end

        subgraph site-server pod
            NGINX[nginx\n:80]
            PVC[(Shared PVC\nsite/current/)]
        end

        CFG[repos.yaml\nConfigMap]
    end

    BROWSER[Browser]

    GH -- "POST /webhook/github/{repo}" --> WH
    WH -- "validate HMAC-SHA256" --> WH
    WH -- "enqueue job" --> Q
    Q --> W
    W --> SYNC
    SYNC --> CAT
    CAT --> STAGE
    STAGE --> BUILD
    BUILD --> SWAP
    SWAP --> PVC
    NGINX -- "serves" --> PVC
    BROWSER -- "GET /" --> NGINX
    RECON -- "detect drift\nenqueue job" --> Q
    CFG -- "load config" --> WH
```

---

## Core Components

### 1. Webhook Receiver (`src/webhook/`)

The public-facing FastAPI service that listens for push events from Git hosts.

| File | Responsibility |
|------|---------------|
| `main.py` | FastAPI app, route definitions, background worker startup |
| `security.py` | HMAC-SHA256 validation (GitHub), token validation (GitLab) |
| `handlers.py` | Parse push payloads, extract changed `.md` file paths |
| `queue.py` | asyncio.Queue with per-repo deduplication and rate limiting |

### 2. Build Pipeline (`src/builder/`)

| File | Responsibility |
|------|---------------|
| `sync.py` | `git clone` on first run, `git pull` on updates |
| `stage.py` | Copies classified files into `docs/{repo}/{category}/` |
| `build.py` | Runs `mkdocs build`, performs atomic symlink swap |
| `reconciler.py` | Hourly sweep comparing HEAD commit vs last indexed |
| `state.py` | Persists last-indexed commit hash and build timestamps |

### 3. Categoriser (`src/categoriser/`)

| File | Responsibility |
|------|---------------|
| `rules.py` | Classification rule constants and `classify_filepath()` |
| `classifier.py` | Scans repo docs, applies rules, returns `ClassifiedDocument` list |
| `pages_gen.py` | Writes `.pages` descriptor files for sidebar ordering |

### 4. Config (`src/config/`)

| File | Responsibility |
|------|---------------|
| `models.py` | Pydantic models for `repos.yaml` schema |
| `loader.py` | Loads config, validates secrets from env vars |

---

## Webhook Flow

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant Git as GitHub / GitLab
    participant WH as Webhook Receiver
    participant Q as Rebuild Queue
    participant W as Background Worker
    participant Sync as Git Sync
    participant Cat as Categoriser
    participant MK as MkDocs Builder
    participant Site as Site (nginx)

    Dev->>Git: git push
    Git->>WH: POST /webhook/github/{repo_name}
    Note over WH: Validate X-Hub-Signature-256\n(HMAC-SHA256 of body)
    WH-->>Git: 200 OK {"rebuild_queued": true}

    WH->>Q: enqueue(repo_name)
    Note over Q: Deduplicate — skip if\nalready queued for this repo\nRate limit — max 1/60s

    Q->>W: dequeue job
    W->>Sync: sync_repo(repo_name)
    Note over Sync: git pull --ff-only origin main
    Sync-->>W: repo_dir path

    W->>Cat: classify_repo(repo_name, docs_root)
    Note over Cat: Scan all .md files\nApply classification rules\nReturn ClassifiedDocument list

    W->>MK: build_portal()
    Note over MK: stage files → docs/\nmkdocs build → site-{timestamp}/\nln -sfn (atomic swap)

    MK-->>Site: site/current → site-{timestamp}/
    Site-->>Dev: Updated docs live ✓
```

---

## Indexer: How Files Are Classified

Every `.md` file is classified into one of three top-level categories. Classification checks the **directory path first**, then the **filename** — so a file at `spec/overview.md` is correctly identified as a Speckit Specification even though `overview` contains no keyword.

```mermaid
flowchart TD
    START([.md file found]) --> DIRCHECK

    DIRCHECK{Any directory\ncomponent matches\nSpeckit keyword?}
    DIRCHECK -- yes --> SPECKIT_DIR[Speckit category\nfrom directory name]
    DIRCHECK -- no --> FILECHECK

    FILECHECK{Filename stem\nmatches Speckit\nkeyword?}
    FILECHECK -- yes --> SPECKIT_FILE[Speckit category\nfrom filename]
    FILECHECK -- no --> GOVCHECK

    GOVCHECK{Exact filename\nmatch: AGENT,\nCONSTITUTION,\nCONTRIBUTING,\nREADME?}
    GOVCHECK -- yes --> PROJDOCS[Project Docs]
    GOVCHECK -- no --> GENERAL[General]

    SPECKIT_DIR --> SUBCAT
    SPECKIT_FILE --> SUBCAT

    SUBCAT{Which keyword?}
    SUBCAT -- spec --> SPEC[Specification]
    SUBCAT -- plan --> PLAN[Plan]
    SUBCAT -- task --> TASKS[Tasks]
    SUBCAT -- implement --> IMPL[Implementation]
```

### Classification Rules

**Speckit keywords** (matched against directory names and filename stem, case-insensitive, first match wins):

| Keyword | Sub-category | Example paths |
|---------|-------------|---------------|
| `spec` | Specification | `spec/api.md`, `feature-spec.md`, `specs/auth.md` |
| `plan` | Plan | `plan/roadmap.md`, `impl-plan.md` |
| `task` | Tasks | `tasks/backlog.md`, `tasks.md` |
| `implement` | Implementation | `implementation/guide.md`, `implement.md` |

**Project Docs** (exact filename match, case-insensitive):

`AGENT.md` · `CONSTITUTION.md` · `CONTRIBUTING.md` · `README.md`

**General** — everything else.

---

## Sidebar Structure

The categorised files produce this navigation hierarchy in the portal:

```
📁 platform                  ← registered repo (top-level tab)
  📁 Speckit
    📄 Specification
    📄 Plan
    📄 Tasks
    📄 Implementation
  📁 Project Docs
    📄 README
    📄 CONTRIBUTING
    📄 AGENT
  📁 General
    📄 (everything else)
```

---

## Reconciliation (Missed Webhook Recovery)

The reconciler runs every hour as a background task. It compares the current HEAD commit of each cloned repo against the last-indexed commit stored in `.portal-state.yaml`. If they differ, it enqueues a rebuild — ensuring the portal recovers from missed webhooks without any manual intervention.

```mermaid
flowchart LR
    TICK([Every 60 minutes]) --> LOOP

    LOOP[For each enabled repo] --> REMOTE
    REMOTE[Get local HEAD\ngit rev-parse HEAD] --> COMPARE

    COMPARE{HEAD == last\nindexed commit?}
    COMPARE -- yes --> SKIP[Skip — up to date]
    COMPARE -- no --> ENQUEUE[Enqueue rebuild]
    COMPARE -- repo not cloned --> ENQUEUE

    ENQUEUE --> LOOP
    SKIP --> LOOP
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)
- Git

### Local Setup

```bash
# 1. Install dependencies
uv sync --extra dev

# 2. Configure your repositories
edit repos.yaml

# 3. Set webhook secrets (any value works locally)
export WEBHOOK_SECRET_PLATFORM=local-dev-secret

# 4. Sync repos and build the portal
uv run python sync_and_build.py

# 5. Serve the site
uv run python -m http.server 8000 --directory site/current
# → Open http://127.0.0.1:8000
```

### Run Tests

```bash
uv run pytest tests/unit/        # 62 tests
uv run pytest tests/integration/ # 12 tests
```

### Webhook Receiver (separate terminal)

```bash
export WEBHOOK_SECRET_PLATFORM=local-dev-secret
uv run uvicorn src.webhook.main:app --port 8001 --reload

# Check health
curl http://127.0.0.1:8001/health

# Simulate a push event
BODY='{"commits":[{"id":"abc","message":"docs update","added":["spec/feature.md"],"modified":[],"removed":[]}]}'
SIG=$(echo -n "$BODY" | openssl dgst -sha256 -hmac "local-dev-secret" | awk '{print "sha256="$2}')
curl -X POST http://127.0.0.1:8001/webhook/github/platform \
  -H "Content-Type: application/json" \
  -H "X-GitHub-Event: push" \
  -H "X-GitHub-Delivery: test-001" \
  -H "X-Hub-Signature-256: $SIG" \
  -d "$BODY"
```

---

## Kubernetes Deployment

```bash
# 1. Build and push the image
docker build -t your-registry/elegant-docs:latest .
docker push your-registry/elegant-docs:latest

# 2. Create webhook secrets
kubectl create secret generic elegant-docs-webhook-secrets \
  --from-literal=WEBHOOK_SECRET_PLATFORM=your-secret

# 3. Update deploy/k8s/configmap.yaml with your repos, then apply
kubectl apply -f deploy/k8s/

# 4. Register the webhook URL in your Git host:
#    https://docs-hooks.your-domain.com/webhook/github/{repo-name}
```

---

## Project Structure

```
src/
├── webhook/        # FastAPI webhook receiver + rebuild queue
├── categoriser/    # Document classification + .pages generation
├── builder/        # Git sync, staging, MkDocs build, reconciler
└── config/         # Configuration models and loader

docs/               # MkDocs source root (repo content staged here at build time)
overrides/          # MkDocs Material theme customisations
deploy/
├── k8s/            # Kubernetes manifests
└── nginx.conf      # nginx site-server config
tests/
├── unit/           # 62 unit tests
└── integration/    # 12 integration tests
```
