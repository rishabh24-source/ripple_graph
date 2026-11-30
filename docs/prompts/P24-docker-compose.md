# P24 - Docker and Compose

**Depends on:** P22, P23. **Goal:** reproducible production images and a one-command local stack.

## Requirements
1. `backend/Dockerfile`: multi-stage, python slim, pinned base (digest documented), wheels built in
   a builder stage, CPU-only PyTorch (use the CPU wheel index to avoid multi-GB CUDA layers), non-root
   user with fixed UID/GID, `tini`/proper signal handling, `git` installed (required), read-only
   root FS compatible (writable only `/data` and `/tmp`), HEALTHCHECK, no build tools in the final
   image, `.dockerignore`. One image, commands: `api` (uvicorn with workers from env), `worker`,
   `migrate`, `retention`.
2. Embedding model handling: build arg to pre-download the configured model into the image OR a
   named volume cache; document both and the offline behaviour.
3. `frontend/Dockerfile`: multi-stage (node build -> nginx-unprivileged), SPA fallback, `/api`
   reverse proxy to the backend, gzip/brotli, long-cache hashed assets, security headers + CSP,
   runtime `/config.json` generated from env at start, non-root, read-only FS compatible.
4. `docker-compose.yml`: services `postgres` (healthcheck, volume), `migrate` (one-shot), `api`,
   `worker` (scalable), `frontend`, `ollama` (profile `llm-local`, GPU optional commented), and
   `otel/prometheus/grafana/tempo` (profile `observability`, wired to the manifests that P26 will
   reuse). Named volumes for data and vector store; env via `.env.compose.example`; healthchecks and
   `depends_on: condition: service_healthy`; resource limits; restart policies.
5. `docker-compose.test.yml` for e2e (ephemeral volumes, fake LLM server).
6. Make targets: `make up`, `make down`, `make logs`, `make e2e-compose`.
7. Supply-chain: Trivy scan and Hadolint in CI; image size recorded; SBOM generation documented.

## Tests / Acceptance
- `docker compose up --build` -> all healthy; `curl localhost:<port>/api/v1/health/ready` ready.
- `docker compose exec api id` -> non-root; `docker run --read-only ...` starts successfully.
- Playwright e2e passes against the composed stack (`make e2e-compose`).
- Scale test: `docker compose up --scale worker=3` processes 20 queued jobs exactly once each.
- Trivy: no HIGH/CRITICAL without a documented, justified ignore entry.
