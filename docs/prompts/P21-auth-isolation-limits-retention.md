# P21 - Auth, isolation, rate limits, retention

**Depends on:** P02. **Goal:** multi-user safety suitable for a deployed service.

## Requirements
1. Users table; registration/login; passwords hashed with argon2id (argon2-cffi); short-lived JWT
   access tokens (HS256 key from secret, or RS256 optional) + rotating refresh tokens in httpOnly,
   SameSite cookies; logout/revocation; personal API tokens (hashed at rest, scoped, shown once) for
   the CLI and CI. Roles: user, admin. Optional OIDC login documented (not required).
2. Ownership: `projects.owner_id`; every project/job/analysis/suggestion/run/notification route
   enforces ownership; other users get 404 (not 403). Parametrised test over ALL routes from the
   OpenAPI document so new routes cannot be forgotten.
3. Rate limiting: upload, git import, analyze, suggestions, test-run, login; token-bucket with a
   shared backend (PostgreSQL-based limiter; in-memory fallback for single process); 429 with
   `Retry-After`; per-user and per-IP.
4. Quotas: max projects per user, total storage per user, upload size (existing), max concurrent
   jobs per user; clear errors.
5. Retention: `python -m app.retention` deletes projects older than `RETENTION_DAYS` (or user-
   requested deletion) including DB rows, files, vectors, notifications; dry-run mode; audit log
   table (login, project create/delete, suggestion accept, test run, settings changes). Account
   deletion endpoint.
6. Hardening: security headers middleware, strict CORS from settings, request body size limits,
   constant-time comparisons, generic auth errors, login throttling/lockout, password policy,
   no secrets in responses/logs.
7. LLM privacy: per-user acknowledgement stored (provider + timestamp); LLM endpoints refuse
   without it; `GET /llm/status` shows provider and whether code leaves the machine; admin can force
   local-only (Ollama).

## Tests
Auth flows incl. expired/tampered/revoked tokens, refresh rotation reuse detection, ownership matrix
over every OpenAPI route (user B -> 404), rate limiting (burst, refill, per-IP vs per-user,
distributed via two app instances on one DB), quotas, retention dry-run vs delete (files and
vectors gone), audit entries, LLM ack enforcement, security-header assertions, no secret leakage in
logs (capture logs).

## Acceptance
Full suites green; `docs/SECURITY.md` with the threat model summary and configuration guidance.
