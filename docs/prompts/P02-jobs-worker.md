# P02 - Background jobs and worker (no UI freezing)

**Depends on:** P01. **Goal:** long operations never run in a request handler.

## Context
`POST /projects/{id}/index` and `/graph` run synchronously; `analyze-diff` and graph reads load
big JSON per request. The frontend (`frontend/src/services/api.ts`) assumes synchronous results.

## Requirements
1. `Job` table: id (uuid), project_id, user_id (nullable until P21), kind, status
   (`queued|running|succeeded|failed|cancelled`), progress (0-100) + message, params JSON,
   result_ref JSON, error JSON, attempts, max_attempts, lease_expires_at, heartbeat_at,
   created_at, started_at, finished_at, idempotency_key (unique per project+kind when set).
2. `app/services/jobs.py`: enqueue, claim (PostgreSQL `FOR UPDATE SKIP LOCKED`; SQLite fallback
   with a transaction lock), heartbeat, complete, fail with retry/backoff, cancel (cooperative),
   stale-lease recovery. A handler registry `@job_handler("index")`. Handlers receive a
   `JobContext` with `progress(pct, msg)` and `check_cancelled()`.
3. Worker entry point `python -m app.worker` (poll interval, graceful SIGTERM: finish or release
   the job). `WORKER_MODE=inline` runs a background thread inside the API for local dev/tests;
   `external` expects separate workers.
4. Convert index, graph build into jobs. Endpoints return `202 {job_id, status_url}`; add
   `GET /jobs/{id}`, `GET /projects/{id}/jobs`, `POST /jobs/{id}/cancel`, and
   `GET /jobs/{id}/events` (SSE progress). Idempotency-Key header supported.
5. Cache loaded graphs/indexes in an LRU keyed by (project, revision fingerprint); invalidate on
   change. Provide a `GraphStore` interface hiding JSON files (later swappable).
6. Frontend: `waitForJob(jobId)` helper with SSE + polling fallback; update index/graph callers
   and show progress. Keep the UI responsive.

## Tests
- Two worker threads never run the same job (50 jobs, each handled exactly once).
- Crash recovery: a job whose lease expired is re-queued; attempts are capped; failure recorded.
- Cancellation stops a long handler; idempotency key returns the same job.
- Index a ~2,000-file synthetic repo via the job path; `/api/v1/health` p95 < 200 ms meanwhile.
- Update tests asserting the old synchronous contract (CONTRACT CHANGES).

## Acceptance
Full suites green; manual: start `python -m app.worker` separately with `WORKER_MODE=external`,
upload a repo from the UI, watch progress, kill the worker mid-job, restart, job completes.
