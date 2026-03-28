# Quickstart: Multi-Repo Documentation Portal

**Feature**: `001-multi-repo-docs-portal`
**Date**: 2026-03-28

This guide covers how to get the portal running locally for development, and how to register a repository so its documentation appears on the site.

---

## Prerequisites

- Python 3.11+
- Docker and Docker Compose (for local K8s-like environment)
- Git
- Access to at least one Git repository with markdown files

---

## Local Development Setup

### 1. Clone the project

```bash
git clone <this-repo-url>
cd elegant-docs
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

Key dependencies installed:
- `mkdocs` — documentation site generator
- `mkdocs-material` — Material theme with built-in search
- `mkdocs-awesome-pages-plugin` — dynamic navigation ordering via `.pages` files
- `fastapi` + `uvicorn` — webhook receiver service
- `gitpython` — git operations for cloning and pulling repos

### 3. Register a repository

Edit `repos.yaml` (or create it from the example):

```yaml
repos:
  - name: my-repo
    git_url: https://github.com/your-org/your-repo.git
    docs_path: docs
    webhook_secret_env: WEBHOOK_SECRET_MY_REPO
    default_branch: main
```

Set the webhook secret environment variable:

```bash
export WEBHOOK_SECRET_MY_REPO=your-secret-here
```

### 4. Run the initial sync and build

```bash
python -m src.builder.sync --all
```

This clones all registered repos, categorises their markdown files, generates `.pages` descriptors, and runs `mkdocs build`.

### 5. Start the portal

In one terminal, start the webhook receiver:

```bash
uvicorn src.webhook.main:app --host 0.0.0.0 --port 8001
```

In another terminal, serve the documentation site:

```bash
cd site && python -m http.server 8000
```

Visit `http://localhost:8000` to see the portal.

---

## Triggering a Rebuild Locally

Simulate a webhook push event:

```bash
python -m src.webhook.test_trigger --repo my-repo
```

Or trigger a full rebuild manually:

```bash
python -m src.builder.sync --repo my-repo
```

---

## Deploying to Kubernetes

### 1. Build and push the Docker image

```bash
docker build -t your-registry/elegant-docs:latest .
docker push your-registry/elegant-docs:latest
```

### 2. Create Kubernetes secrets

```bash
kubectl create secret generic webhook-secrets \
  --from-literal=WEBHOOK_SECRET_MY_REPO=your-secret-here
```

### 3. Update the repo ConfigMap

Edit `deploy/k8s/configmap.yaml` with your `repos.yaml` content, then apply:

```bash
kubectl apply -f deploy/k8s/
```

### 4. Verify deployment

```bash
kubectl get pods
kubectl logs deployment/webhook-receiver
```

The portal is accessible via the Ingress URL configured in `deploy/k8s/ingress.yaml`.

---

## Adding a New Repository

1. Add the repo entry to `repos.yaml` (or the ConfigMap in K8s).
2. Add the webhook secret (environment variable or K8s Secret).
3. Register the portal's webhook URL in the Git repository's settings (see webhook registration guide in `contracts/webhook-api.md`).
4. Trigger an initial sync: `python -m src.builder.sync --repo {name}` (or restart the pod in K8s — it syncs all repos on startup).

---

## Directory Structure

```
elegant-docs/
├── src/
│   ├── webhook/          # FastAPI webhook receiver service
│   ├── categoriser/      # Document classification logic
│   ├── builder/          # MkDocs build orchestration & git sync
│   └── config/           # Configuration models (repos.yaml schema)
├── overrides/            # MkDocs Material theme customisations
├── docs/                 # MkDocs source root (generated content — gitignored for repo content)
│   └── .meta/            # Portal-level static pages (home, about)
├── site/                 # MkDocs build output (gitignored)
├── deploy/
│   └── k8s/              # Kubernetes manifests
│       ├── webhook-deployment.yaml
│       ├── serve-deployment.yaml
│       ├── pvc.yaml
│       ├── services.yaml
│       ├── ingress.yaml
│       ├── configmap.yaml
│       └── secrets.yaml  # Template only — real secrets created via kubectl
├── tests/
│   ├── unit/
│   └── integration/
├── mkdocs.yml            # MkDocs configuration
├── repos.yaml            # Repository registry (operator-managed)
└── requirements.txt
```
