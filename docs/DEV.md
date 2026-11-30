# Development

RippleGraph requires Python 3.12, Node.js 22, npm, and Git. The root `Makefile` targets are for
Linux and macOS. Run commands from the repository root unless noted otherwise.

| Task | Linux/macOS | Windows PowerShell |
| --- | --- | --- |
| Install | `make install` | `python -m pip install -r backend/requirements-dev.txt; Push-Location frontend; npm ci; Pop-Location` |
| Backend tests | `make test` | `Push-Location backend; python -m pytest -q; Pop-Location` |
| Coverage | `make cov` | `Push-Location backend; python -m pytest -q --cov; Pop-Location` |
| All lint | `make lint` | `Push-Location backend; python -m ruff check app tests; Pop-Location; Push-Location frontend; npm run lint; Pop-Location` |
| Format | `make fmt` | `Push-Location backend; python -m ruff format app tests; Pop-Location; Push-Location frontend; npm run lint -- --fix; Pop-Location` |
| Backend server | `make run-backend` | `Push-Location backend; python -m uvicorn app.main:app --reload; Pop-Location` |
| Frontend server | `make run-frontend` | `Push-Location frontend; npm run dev; Pop-Location` |

Coverage uses branch measurement and enforces the floor in `backend/.coveragerc`. CI runs backend
lint and coverage plus frontend lint and production build on every push and pull request.

## Database and storage

The application automatically runs Alembic migrations at startup. Set `DB_AUTO_MIGRATE=false`
only for tests or deployments that run migrations separately. From `backend/`, use
`python -m app.db_cli upgrade`, `python -m app.db_cli current`, or
`python -m app.db_cli downgrade`.

New project data lives below `STORAGE_PATH/projects`. Reads remain compatible with the former
`repositories` and `indexes` directories; existing installations do not need an eager data move.

TODO: verify the complete backend suite against PostgreSQL in an environment with a running test
database: `TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost/ripplegraph_test python -m pytest -q --cov`.

## Background workers

Indexing and graph construction are durable jobs. For local development, `WORKER_MODE=inline`
runs a worker thread with the API. In deployed environments, set `WORKER_MODE=external` for
both processes and start one or more workers from `backend` with `python -m app.worker`.
Workers lease jobs, renew progress through heartbeats, retry bounded failures, and recover work
after an expired lease. `SIGTERM` stops polling and lets the active handler finish.

The job API is available under `/api/v1/jobs`; enqueue endpoints return HTTP 202 and accept an
`Idempotency-Key` header. Clients can observe `/jobs/{id}/events` with SSE or poll
`/jobs/{id}` when streaming is unavailable.

