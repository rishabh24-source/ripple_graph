# P01 - Database migrations, settings, storage layout

**Depends on:** P00. **Goal:** production-grade persistence foundations used by all later prompts.

## Context
`database.py` uses `Base.metadata.create_all`; `config.py` has a few settings; storage paths are
hard-coded in `project_service.py` and `indexing_service.py` (`INDEX_ROOT`). A test asserts the
exact table set `{projects, index_runs, analyses, suggestions}`.

## Requirements
1. Add Alembic (`backend/alembic/`, `alembic.ini`) with an initial migration reproducing the
   current schema exactly, runnable on SQLite and PostgreSQL. `initialise_database()` runs
   `alembic upgrade head` (programmatically) unless `DB_AUTO_MIGRATE=false`. Provide
   `python -m app.db_cli upgrade|downgrade|current`. Tests may still use create_all via a flag.
2. Extend `Settings` (all documented in `.env.example`, validated, typed): environment
   (`dev|test|prod`), `storage_path`, `max_edit_mb` (default 1), `worker_mode`
   (`inline|external`), `log_level`, `log_json`, `public_base_url`, `retention_days`, plus
   placeholders consumed by later prompts (jwt, llm, embedding, runner) with safe defaults.
   In `prod`, refuse to start with default/empty secrets or `*` CORS.
3. Create `app/storage/layout.py`: the only place that knows paths:
   `projects/{id}/{source,working}`, `projects/{id}/revisions/{revision_id}/{index.json,graph.json}`,
   `projects/{id}/vectors/{revision_id}`, `projects/{id}/runs/{run_id}`. Keep legacy locations
   readable (existing `repositories/{id}/...` and `indexes/{id}`) through a compatibility
   resolver; do not break existing data. Replace direct path construction everywhere.
4. Add a `Revision` concept table: `id, project_id, kind (baseline|working), fingerprint,
   created_at`. Fingerprint = deterministic content hash of the tree (function in
   `working_copy.py`, using `git ls-files -s` + untracked file hashes; ignore ignored paths).
5. Add typed repository helpers (`app/database/repositories.py`) so API code does not open
   sessions directly.

## Tests
- Migration up/down on SQLite; on PostgreSQL when `TEST_DATABASE_URL` is set (add a CI job with a
  postgres service container that runs the suite against it).
- Settings validation (prod refuses weak config), layout resolver (legacy + new), fingerprint is
  stable across runs and changes on any file edit/rename/delete.
- Update the table-set test to include new tables; list it under CONTRACT CHANGES.

## Acceptance
- Fresh DB -> `python -m app.db_cli upgrade` -> app boots; old storage directory still works.
- Full suites green on SQLite AND on PostgreSQL (CI job).
