# Tasks: Multi-Repo Documentation Portal

**Input**: Design documents from `/specs/001-multi-repo-docs-portal/`
**Prerequisites**: plan.md ✅, spec.md ✅, research.md ✅, data-model.md ✅, contracts/ ✅, quickstart.md ✅

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no incomplete-task dependencies)
- **[Story]**: Which user story this task belongs to (US1–US4)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and directory structure

- [x] T001 Create full project directory structure per quickstart.md (`src/webhook/`, `src/categoriser/`, `src/builder/`, `src/config/`, `overrides/`, `docs/.meta/`, `deploy/k8s/`, `tests/unit/`, `tests/integration/`)
- [x] T002 Create `requirements.txt` with all dependencies: mkdocs, mkdocs-material, mkdocs-awesome-pages-plugin, fastapi, uvicorn, gitpython, pydantic, httpx, pytest, pytest-asyncio
- [x] T003 [P] Create multi-stage `Dockerfile` (builder stage: Python + MkDocs; server stage: nginx) at repo root
- [x] T004 [P] Create `docker-compose.yml` for local development mirroring K8s topology (webhook-receiver + nginx site-server + shared volume) at repo root
- [x] T005 [P] Configure linting and formatting tools: create `pyproject.toml` with ruff and black settings
- [x] T006 [P] Create `repos.yaml` example file with two sample repository entries (matching data-model.md schema) at repo root
- [x] T007 [P] Create `__init__.py` files in all `src/` sub-packages to make them importable

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [x] T008 Create Pydantic repository config models (`RepositoryConfig`, `PortalConfig`) with all fields from data-model.md in `src/config/models.py`
- [x] T009 Implement configuration loader that reads `repos.yaml`, validates schema, resolves webhook secrets from environment variables, and raises descriptive errors for missing secrets in `src/config/loader.py`
- [x] T010 [P] Implement structured logging setup (JSON-formatted, log-level from env var) and shared error types in `src/config/logging_config.py`
- [x] T011 Implement `git clone` (first run) and `git pull` (subsequent runs) operations per registered repository into a configurable working directory in `src/builder/sync.py`
- [x] T012 [P] Implement portal state file read/write operations (last indexed commit hash per repo, last build timestamp) using the schema from data-model.md in `src/builder/state.py`
- [x] T013 [P] Create base `docs/.meta/index.md` portal home page (welcome page listing registered repos) and `mkdocs.yml` with Material theme base configuration (no hardcoded nav, plugin slots for awesome-pages)
- [x] T014 [P] Unit tests for config model validation (required fields, name slug rules, docs_path traversal rejection) in `tests/unit/test_config.py`

**Checkpoint**: Foundation ready — git sync, config loading, and state management work. User story implementation can begin.

---

## Phase 3: User Story 1 — Register and Monitor Repositories (Priority: P1) 🎯 MVP

**Goal**: Operator registers repositories; system detects markdown changes via webhook and rebuilds the portal automatically within 60 seconds. Zero-downtime updates while build runs.

**Independent Test**: Register one repository, modify a markdown file, send a simulated GitHub webhook push event, and confirm the updated content is live on the portal within 60 seconds.

### Implementation for User Story 1

- [x] T015 [US1] Implement HMAC-SHA256 signature validation for GitHub (`X-Hub-Signature-256` header, constant-time comparison) and token validation for GitLab (`X-Gitlab-Token` header) in `src/webhook/security.py`
- [x] T016 [US1] Implement `asyncio.Queue`-backed rebuild job manager with per-repo deduplication (skip if same repo already queued) and rate limiting (max 1 rebuild enqueue per repo per 60 seconds) in `src/webhook/queue.py`
- [x] T017 [US1] Implement GitHub push event handler: validate event type, extract changed `.md` file paths, call queue manager in `src/webhook/handlers.py`
- [x] T018 [P] [US1] Implement GitLab push event handler (same interface as GitHub handler, reads GitLab payload schema) in `src/webhook/handlers.py`
- [x] T019 [US1] Create FastAPI app with routes: `POST /webhook/github/{repo_name}`, `POST /webhook/gitlab/{repo_name}`, `GET /health`, `GET /status` — all matching the contract in `contracts/webhook-api.md` — in `src/webhook/main.py`
- [x] T020 [US1] Implement background worker that consumes jobs from the rebuild queue: calls `sync.py` to pull latest commits, then triggers `build.py` in `src/webhook/main.py` (startup event)
- [x] T021 [US1] Implement `mkdocs build` invocation that outputs to a timestamped staging directory, then atomically swaps the `/site/current` symlink (`ln -sfn`) and prunes all but the last 3 build directories in `src/builder/build.py`
- [x] T022 [US1] Implement hourly reconciliation background task: compares HEAD commit hash of each repo (via `git ls-remote`) to last-indexed state, triggers rebuild for any repo with uncommitted drift in `src/builder/reconciler.py`
- [x] T023 [P] [US1] Unit tests for webhook security validation (valid HMAC, tampered payload, missing header, GitLab token) in `tests/unit/test_security.py`
- [x] T024 [P] [US1] Unit tests for queue manager (deduplication when same repo queued twice, rate-limit enforcement, job status transitions) in `tests/unit/test_queue.py`
- [x] T025 [US1] Integration test: simulate GitHub push webhook → verify rebuild is triggered → verify updated markdown content is served at expected URL in `tests/integration/test_webhook_flow.py`
- [x] T026 [US1] Integration test: advance a repo HEAD manually → run reconciler → verify it detects drift and triggers rebuild in `tests/integration/test_reconciler.py`

**Checkpoint**: User Story 1 fully functional. A registered repo's markdown changes are reflected on the portal within 60 seconds of a webhook event. Portal stays live during rebuilds.

---

## Phase 4: User Story 2 — Browse Documentation via Tree Sidebar (Priority: P2)

**Goal**: Sidebar shows repo → category → document hierarchy. Speckit docs ordered as Specification → Plan → Tasks → Implementation. Governance docs in "Project Docs". Everything else in "General". Expand/collapse works per repo and category.

**Independent Test**: Register two repos with varied document types (including Speckit and governance files). Open the portal, expand each repo in the sidebar, and verify all documents appear under the correct category nodes with Speckit sub-categories in the correct order.

### Implementation for User Story 2

- [x] T027 [US2] Define classification rule constants (Speckit patterns: `spec`, `plan`, `task`, `implement`; Project Docs exact-match filenames: `AGENT.md`, `CONSTITUTION.md`, `CONTRIBUTING.md`, `README.md`; fallback: `GENERAL`) with priority ordering in `src/categoriser/rules.py`
- [x] T028 [US2] Implement document classifier: scans all `.md` files in a repo's docs path, applies rules from `rules.py` in priority order, returns a `Document` record with `category` and `sub_category` for each file in `src/categoriser/classifier.py`
- [x] T029 [US2] Implement `.pages` descriptor file generator: groups classified documents into the correct sidebar hierarchy and writes `.pages` YAML files into each repo's working directory so `mkdocs-awesome-pages-plugin` picks up the correct ordering in `src/categoriser/pages_gen.py`
- [x] T030 [US2] Create custom MkDocs `on_files` plugin hook that: (a) reads each registered repo's working directory, (b) runs the classifier, (c) injects classified files into MkDocs' file list with repo-namespaced URL paths (`/{repo_name}/{category}/{slug}`), preventing duplicate-filename collisions in `src/mkdocs_plugin/plugin.py`
- [x] T031 [US2] Register the custom plugin in `mkdocs.yml` and configure Material navigation features: `navigation.tabs`, `navigation.tabs.sticky`, `navigation.sections`, `navigation.expand`, `navigation.indexes`
- [x] T032 [US2] Add breadcrumb trail to every document page showing `{Repo} → {Category} → {Document Title}` using a Material theme override partial in `overrides/partials/breadcrumbs.html`
- [x] T033 [P] [US2] Unit tests for document classifier covering all rule patterns (Speckit priority ordering, Project Docs exact match, General fallback, ambiguous filenames) in `tests/unit/test_classifier.py`
- [x] T034 [P] [US2] Unit tests for `.pages` generator (correct YAML structure for single-repo with all category types, empty categories omitted) in `tests/unit/test_pages_gen.py`

**Checkpoint**: User Story 2 fully functional. Sidebar displays correct hierarchy for all document types. Repo URL namespacing prevents collisions.

---

## Phase 5: User Story 3 — Global Search Across All Repositories (Priority: P3)

**Goal**: Search bar queries all repos simultaneously. Every result shows the source repository name as a visible label. Clicking a result navigates directly to the document with the search term highlighted.

**Independent Test**: Index two repos containing documents with the same keyword. Search for that keyword. Verify results from both repos appear, each labelled with their repository name. Click a result and verify in-page highlighting.

### Implementation for User Story 3

- [x] T035 [US3] Enable and configure the Material built-in search plugin in `mkdocs.yml` with `search.suggest`, `search.highlight`, and `search.share`
- [x] T036 [US3] Extend the custom `on_files` plugin to annotate each document's MkDocs metadata (`meta.repo_name`) so the search index includes repository provenance per document in `src/mkdocs_plugin/plugin.py`
- [x] T037 [US3] Create a Material search result override that renders the `repo_name` metadata as a coloured badge/prefix on each search result entry in `overrides/partials/search-result.html`
- [x] T038 [P] [US3] Create custom CSS for the repo attribution badge in search results (distinct colour per repo using CSS custom properties, accessible contrast ratios) in `overrides/assets/stylesheets/search-attribution.css`
- [x] T039 [US3] Add search result attribution CSS to `mkdocs.yml` extra CSS list
- [x] T040 [US3] Integration test: build portal with two repos sharing a keyword → send search query via headless browser or search index inspection → verify results contain repo labels for both repos in `tests/integration/test_search_attribution.py`

**Checkpoint**: User Story 3 fully functional. Global search returns cross-repo results, each clearly labelled with the source repository. Highlighting works on result navigation.

---

## Phase 6: User Story 4 — Visually Impressive Portal Experience (Priority: P4)

**Goal**: Polished, professional design. Clean typography, intuitive navigation, consistent spacing. Fully functional on desktop (1440px) and tablet (768px) without horizontal scrolling. 80%+ stakeholder approval rating.

**Independent Test**: Open the portal on a 1440px desktop browser and a 768px tablet viewport. Verify layout integrity, typography, and navigation usability. Conduct a stakeholder walkthrough session.

### Implementation for User Story 4

- [x] T041 [US4] Design and implement custom Material theme colour palette, typography (font choices, heading scale, code font), and spacing overrides in `overrides/assets/stylesheets/theme.css`
- [ ] T042 [P] [US4] Add custom portal logo and favicon in `overrides/assets/images/` and reference them in `mkdocs.yml` theme configuration
- [x] T043 [US4] Create a visually styled portal home page (`docs/.meta/index.md`) with repo cards or a grid layout showing registered repositories and their document counts using Material's grid extensions
- [ ] T044 [P] [US4] Implement responsive layout validation: verify sidebar collapses correctly to a hamburger menu at 768px and all content pages render without horizontal scrolling — document findings in `tests/responsive-check.md`
- [x] T045 [US4] Register all custom CSS and JavaScript overrides in `mkdocs.yml` `extra_css` and `extra_javascript` lists; verify no console errors in the browser

**Checkpoint**: User Story 4 complete. Visual design reviewed and approved by stakeholders. Layout verified at both target screen widths.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Kubernetes deployment, edge case hardening, and final production readiness

- [x] T046 [P] Create Kubernetes `pvc.yaml` defining the shared site PersistentVolumeClaim (supports ReadWriteOnce for builder, ReadOnlyMany for site-server) in `deploy/k8s/pvc.yaml`
- [x] T047 [P] Create Kubernetes `webhook-deployment.yaml` (webhook-receiver Deployment with 1 replica, liveness/readiness probe on `GET /health`, mounts PVC and webhook-secrets Secret) in `deploy/k8s/webhook-deployment.yaml`
- [x] T048 [P] Create Kubernetes `serve-deployment.yaml` (nginx site-server Deployment with 2+ replicas, mounts PVC read-only, serves from `/site/current`) in `deploy/k8s/serve-deployment.yaml`
- [x] T049 [P] Create Kubernetes `services.yaml` (ClusterIP for internal communication; LoadBalancer or Ingress for external portal and webhook endpoints) in `deploy/k8s/services.yaml`
- [x] T050 [P] Create Kubernetes `configmap.yaml` containing `repos.yaml` content as a ConfigMap; implement ConfigMap watch in webhook-receiver to reload repo list without pod restart in `deploy/k8s/configmap.yaml` + `src/config/loader.py`
- [x] T051 [P] Create Kubernetes `secrets.yaml` template (placeholder values only — real secrets applied via `kubectl create secret`) in `deploy/k8s/secrets.yaml`
- [x] T052 Add large-file guard in `src/categoriser/classifier.py`: skip `.md` files exceeding a configurable size limit (default 5MB), log a warning with the file path
- [x] T053 [P] Add repository-unavailable handling in `src/builder/sync.py`: catch git operation failures, log a warning with the repo name, mark repo as `SYNC_FAILED` in state file, do not abort other repos' syncs
- [x] T054 [P] Add repo removal handling in `src/config/loader.py` and `src/builder/build.py`: when a repo is removed from `repos.yaml`, delete its working directory content, remove its state entry, and trigger a full portal rebuild
- [x] T055 Validate the full `quickstart.md` walkthrough end-to-end: clone project, install dependencies, register one real test repo, trigger a sync + build, verify portal is accessible at `localhost:8000`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — start immediately
- **Foundational (Phase 2)**: Depends on Phase 1 completion — **BLOCKS all user stories**
- **US1 (Phase 3)**: Depends on Phase 2 — no dependency on US2/US3/US4
- **US2 (Phase 4)**: Depends on Phase 2 — no dependency on US3/US4; benefits from US1 being runnable but independently testable
- **US3 (Phase 5)**: Depends on Phase 2 — no dependency on US4; requires the MkDocs build pipeline from US1 to generate a search index
- **US4 (Phase 6)**: Depends on Phase 2 — no dependency on other stories
- **Polish (Phase 7)**: Depends on all desired user stories being complete

### User Story Dependencies

- **US1 (P1)**: No story dependencies. First story to implement. Delivers the core sync→build→serve pipeline.
- **US2 (P2)**: No hard dependency on US1 (categoriser can be developed independently), but the portal is only meaningful to demonstrate once US1's pipeline is running.
- **US3 (P3)**: The search index is populated during the MkDocs build (US1 pipeline). US3 adds attribution metadata and UI overrides — no hard code dependency on US2.
- **US4 (P4)**: Fully independent. Theme overrides and CSS do not depend on any other story's logic.

### Within Each User Story

- Models / rule definitions before services that use them
- Services before the FastAPI routes that call them
- Core logic implementation before integration tests
- Commit after each logical group of tasks

### Parallel Opportunities

- All Phase 1 tasks marked [P] can run in parallel
- All Phase 2 tasks marked [P] can run in parallel within Phase 2
- Once Phase 2 is complete, US1/US2/US3/US4 phases can be worked in parallel by different developers
- Within US1: T017 and T018 (GitHub and GitLab handlers) can run in parallel
- Within US2: T033 and T034 (unit tests) can run in parallel with T027 implementation
- Within US3: T038 (CSS) can run in parallel with T036 and T037

---

## Parallel Example: User Story 1

```bash
# After Foundational phase completes:

# These can run in parallel (independent files):
Task T015: src/webhook/security.py
Task T016: src/webhook/queue.py

# After T015 and T016 complete, these can run in parallel:
Task T017: handlers.py — GitHub handler (uses security.py)
Task T018: handlers.py — GitLab handler (same file as T017, but additive — coordinate with T017 developer)

# After handlers complete:
Task T019: src/webhook/main.py — FastAPI app (uses handlers + queue)
Task T021: src/builder/build.py — atomic symlink build (independent of webhook code)

# Unit tests run in parallel with implementation (write tests first):
Task T023: tests/unit/test_security.py  [P with T015]
Task T024: tests/unit/test_queue.py     [P with T016]
```

---

## Parallel Example: User Story 2

```bash
# These can run in parallel (independent files):
Task T027: src/categoriser/rules.py           — rule constants
Task T033: tests/unit/test_classifier.py      — classifier tests (write first, expect fail)
Task T034: tests/unit/test_pages_gen.py       — pages gen tests (write first, expect fail)

# After T027:
Task T028: src/categoriser/classifier.py      — uses rules.py
Task T029: src/categoriser/pages_gen.py       — uses rules.py + classifier output

# After T028 + T029:
Task T030: src/mkdocs_plugin/plugin.py        — uses classifier + pages_gen
Task T031: mkdocs.yml                         — configure plugin + navigation features  [P with T030]
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational
3. Complete Phase 3: User Story 1 (webhook → sync → build → serve)
4. **STOP and VALIDATE**: Send a test webhook, confirm content updates within 60 seconds
5. Demo with single registered repository

### Incremental Delivery

1. Setup + Foundational → core sync and config ready
2. US1 → webhook pipeline working → **MVP: content auto-updates** 🚀
3. US2 → sidebar hierarchy correct → structured navigation
4. US3 → search with repo attribution → full discovery experience
5. US4 → visual polish → stakeholder sign-off
6. Polish phase → K8s deployment → production ready

### Parallel Team Strategy

With multiple developers, once Foundational (Phase 2) is complete:

- **Developer A**: US1 (webhook receiver + rebuild pipeline)
- **Developer B**: US2 (categoriser + sidebar navigation)
- **Developer C**: US4 (theme overrides — fully independent)
- US3 can follow US1 (needs a working build pipeline for search index)

---

## Notes

- [P] tasks = different files or no incomplete-task dependencies — safe to parallelise
- [USn] label traces each task to its user story for independent delivery tracking
- Each user story has a clear checkpoint — validate independently before moving on
- `repos.yaml` is the single operator interface — no UI for repo management in v1
- Webhook secrets are never in config files — always resolved from environment variables
- The atomic symlink swap (`ln -sfn`) is the key to zero-downtime updates — do not replace it with a file copy
- File size guard (T052) and repo-unavailability handling (T053) are edge cases — implement in Polish phase, not as blockers
