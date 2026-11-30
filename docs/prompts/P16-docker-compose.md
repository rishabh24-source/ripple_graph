# P16 — Production containers and Docker Compose
**Source:** original P24. **Depends on:** P15.

## Requirements
- Backend multi-stage Python-slim image, pinned base, CPU-only ML dependencies, non-root fixed UID/GID, signal handling, required git, writable paths limited to data/tmp, healthcheck, `.dockerignore`, no build tools in runtime. One image supports API, worker, migrate and retention commands.
- Frontend multi-stage Node → unprivileged nginx image with SPA fallback, `/api` proxy, compressed assets, cache/security headers, CSP and runtime `/config.json`; non-root/read-only compatible.
- Handle embedding models by documented pre-download or named cache volume; document offline behavior.
- Compose stack: PostgreSQL, one-shot migration, API, scalable worker, frontend, optional Ollama profile and optional observability profile. Add healthchecks, healthy dependencies, named volumes, resource/restart policies and example env file.
- Add isolated Compose e2e stack with fake LLM. Add `make up/down/logs/e2e-compose`.
- CI scans images with Trivy and Dockerfiles with Hadolint; document image size and SBOM.

## Tests / acceptance
`docker compose up --build` becomes healthy and readiness endpoint succeeds. Verify API runs non-root and read-only-root compatible. Playwright e2e passes against Compose. Three workers process 20 queued jobs exactly once. Trivy has no unexplained HIGH/CRITICAL findings. Never put real secrets in Compose files.
