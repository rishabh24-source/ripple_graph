# RippleGraph

**Pre-merge code change impact prediction for Python repositories.**

RippleGraph parses Python repositories into symbol-level dependency and call graphs, maps `git diff` changes to atomic symbol edits, traverses downstream callers via reverse-BFS to compute blast radius and risk scores, and surfaces affected tests, AI-assisted briefings/fix suggestions, and pre-merge approval gates across a web dashboard, CLI, and CI/CD pipelines.

---

## Key Capabilities

- **Repository Ingestion & Git-Backed Working Copy**
  - Safe ZIP upload (zip-slip guarded) and SSRF-guarded Git clone (`backend/app/ingestion`).
  - Isolated Git-backed working copy anchored at `refs/ripplegraph/baseline` (`backend/app/services/working_copy.py`), supporting in-app file editing, revert, diffing, and baseline reset.
- **Pure Python AST Indexing & Graph Engine (`backend/app/engine/`)**
  - Extracts modules, classes, methods, functions, imports, and call sites via Python `ast`.
  - Builds a directed NetworkX dependency/call graph (`CONTAINS_*`, `IMPORTS`, `CALLS` edges with `call_sites` evidence) persisted as node-link JSON.
- **Change Impact & Risk Analysis (`backend/app/impact/`)**
  - Maps unified diffs to changed symbols, runs reverse-BFS over `CALLS` edges for 1-hop direct and multi-hop transitive impact, discovers affected tests, and computes a deterministic risk score (`0–100`) and gate status.
- **Durable Background Jobs & Watchdog (`backend/app/worker.py`, `backend/app/watchdog_daemon.py`)**
  - Database-backed job queue (`WORKER_MODE=inline` for local dev, `WORKER_MODE=external` for dedicated worker processes) with heartbeats, lease recovery, `Idempotency-Key` support, and SSE progress streaming (`/api/v1/jobs/{job_id}/events`).
- **AI-Assisted Analysis & Test Runner (`backend/app/api/analysis.py`, `backend/app/retrieval/`, `backend/app/reporting/`)**
  - Optional LLM-powered impact briefings, fix suggestions, and test generation, plus sandboxed test execution (`POST /api/v1/projects/{project_id}/tests/run`).
- **Web Dashboard & Mobile Gate (`frontend/`)**
  - React 19 + TypeScript + Vite UI featuring a Project Explorer with Monaco Editor (`@monaco-editor/react`), interactive Dependency Graph (`@xyflow/react` + `@dagrejs/dagre`), Change Analysis, DevOps Workflow console, and a Capacitor Android Mobile Gate view.
- **CLI & CI/CD Pre-Merge Gate (`backend/app/cli.py`)**
  - `ripplegraph analyze` inspects local or staged Git diffs and outputs `ascii`, `json`, or `github-comment` reports, exiting `1` when risk meets or exceeds `--threshold` (unless `--override` is passed).
- **Notifications, Approvals & Observability**
  - Approval workflow (`/api/v1/projects/{project_id}/approvals`), Slack/Discord/Email/Webhook alerts (`/api/v1/notifications/*`), and Prometheus `/metrics` + Grafana dashboards (`observability/`).

---

## Architecture Overview

```text
aidevops/
├── backend/
│   ├── alembic/                  # Database migrations (SQLite / PostgreSQL)
│   ├── app/
│   │   ├── api/                  # FastAPI routers (projects, changes, jobs, analysis, approvals, notifications, watchdog)
│   │   ├── database/             # SQLAlchemy models & repositories
│   │   ├── engine/               # Pure analysis engine (no FastAPI/SQLAlchemy/config imports)
│   │   ├── graph/                # NetworkX graph builder, queries, persistence
│   │   ├── impact/               # Diff parser, symbol mapper, reverse-BFS impact analyzer
│   │   ├── indexing/             # AST symbol/dependency extraction & test discovery
│   │   ├── ingestion/            # Safe ZIP & SSRF-guarded Git import
│   │   ├── reporting/            # Impact & AI reporting helpers
│   │   ├── retrieval/            # Code context retrieval for AI endpoints
│   │   ├── services/             # Working copy, durable jobs, notifications, approvals, test runner
│   │   ├── cli.py                # `ripplegraph analyze` CLI
│   │   ├── main.py               # FastAPI app, CORS, telemetry, lifespan
│   │   ├── worker.py             # External job worker entrypoint
│   │   └── watchdog_daemon.py    # Health watchdog daemon
│   └── tests/                    # Pytest suite
├── frontend/
│   ├── src/pages/                # ProjectExplorer, DependencyGraph, ChangeAnalysis, DevOpsWorkflow, MobileApp
│   ├── src/services/             # Typed API client & OpenAPI-generated types
│   ├── Dockerfile                # Multi-stage Node 22 build -> nginx:1.27-alpine runtime
│   └── nginx.conf                # SPA fallback + /api/ reverse proxy to backend:8000
├── k8s/                          # Kubernetes manifests (backend, worker, frontend, postgres, watchdog, ingress, HPA)
├── observability/                # Prometheus config & Grafana provisioning/dashboards
├── docs/                         # DEV.md, STATUS.md, and implementation prompt specs
├── docker-compose.yml            # Full local stack (Postgres, API, worker, Nginx frontend, Prometheus, Grafana, watchdog)
├── render.yaml                   # Render blueprint (API + static frontend)
└── Makefile                      # Linux/macOS dev tasks
```

---

## Quick Start

### Prerequisites
- **Python 3.12** (3.11+ supported by `backend/pyproject.toml`)
- **Node.js 22** & **npm**
- **Git**

### 1. Local Development (Backend + Frontend)

Copy the environment template and adjust values if needed:

```bash
cp backend/.env.example backend/.env
```

**Linux / macOS (`Makefile`):**
```bash
make install
make run-backend    # FastAPI on http://localhost:8000 (inline worker + SQLite by default)
make run-frontend   # Vite dev server on http://localhost:5173
```

**Windows (PowerShell):**
```powershell
python -m pip install -r backend/requirements-dev.txt
Push-Location frontend; npm ci; Pop-Location

# Terminal 1 — Backend
Push-Location backend; python -m uvicorn app.main:app --reload; Pop-Location

# Terminal 2 — Frontend
Push-Location frontend; npm run dev; Pop-Location
```

The backend automatically runs Alembic migrations on startup (`DB_AUTO_MIGRATE=true`) and stores SQLite/project artifacts under `STORAGE_PATH` (`../storage` relative to `backend/`).

### 2. Docker Compose (Full Stack)

Run PostgreSQL, FastAPI backend, external worker, Nginx-served frontend, Prometheus, Grafana, and the watchdog daemon:

```bash
docker compose up --build
```

- **Frontend (Nginx):** `http://localhost:5173` (proxies `/api/` to `backend:8000`)
- **Backend API & OpenAPI docs:** `http://localhost:8000/docs`
- **Prometheus:** `http://localhost:9090`
- **Grafana:** `http://localhost:3000` (dev credentials in `docker-compose.yml`)

---

## CLI Usage (`ripplegraph`)

Install the backend package (e.g. `pip install -e ./backend`) or run via `python -m app.cli`:

```bash
# Analyze working tree / staged diff in a repository
ripplegraph analyze --repo /path/to/repo --threshold 45.0 --format ascii

# Output GitHub PR comment markdown
ripplegraph analyze --repo /path/to/repo --format github-comment --out pr-comment.md

# Output JSON and allow override even if risk >= threshold
ripplegraph analyze --repo /path/to/repo --format json --override
```

Exit codes: `0` (safe or overridden), `1` (blocked: risk >= threshold), `2` (invalid input or execution error).

---

## Configuration

All settings are managed via `backend/app/config.py` and documented in `backend/.env.example`:

- **Core:** `ENVIRONMENT` (`dev`/`test`/`prod`), `STORAGE_PATH`, `DATABASE_URL` (defaults to SQLite under `STORAGE_PATH` when omitted), `DB_AUTO_MIGRATE`, `CORS_ORIGINS`, `MAX_UPLOAD_MB`, `MAX_EDIT_MB`.
- **Workers:** `WORKER_MODE` (`inline` | `external`), `WORKER_POLL_INTERVAL_SECONDS`, `WORKER_LEASE_SECONDS`, `WORKER_HEARTBEAT_SECONDS`.
- **Security & Auth:** `JWT_SECRET` (must be non-default when `ENVIRONMENT=prod`), `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_MINUTES`, `GITHUB_TOKEN`.
- **AI / Embeddings (optional):** `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_TIMEOUT_SECONDS`, `EMBEDDING_MODEL`.
- **Test Runner & CLI Gate:** `ENABLE_TEST_RUNNER`, `RUNNER_TIMEOUT_SECONDS`, `RUNNER_MEMORY_MB`, `CLI_BLOCK_THRESHOLD`.
- **Notifications:** `SLACK_WEBHOOK_URL`, `DISCORD_WEBHOOK_URL`, `GENERIC_WEBHOOK_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `NOTIFICATION_RECIPIENTS`.

---

## Testing & Linting

**Backend:**
```bash
cd backend
python -m pytest -q          # Run full test suite
python -m pytest -q --cov    # Run tests with branch coverage
python -m ruff check app tests
```

**Frontend:**
```bash
cd frontend
npm test                     # Vitest unit/accessibility tests
npm run lint                 # oxlint
npm run build                # TypeScript check + Vite production build
npm run types:check          # Verify OpenAPI client types match backend/openapi.json
```

---

## Deployment Notes

- **Kubernetes (`k8s/`):** Includes manifests for PostgreSQL, backend, external worker, watchdog, Nginx frontend (`k8s/frontend.yaml`), NGINX Ingress (`k8s/ingress.yaml` with `100m` proxy body size), and HPA (`k8s/hpa.yaml`).
- **Render (`render.yaml`):** Deploys `ripplegraph-api` (Docker) + managed Postgres and `ripplegraph-web` as a static site with `/* -> /index.html` rewrite.

For detailed development conventions and current prompt-by-prompt implementation status, see [`docs/DEV.md`](docs/DEV.md) and [`docs/STATUS.md`](docs/STATUS.md).
