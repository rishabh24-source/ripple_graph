# P23 - Telemetry in code

**Depends on:** P09, P13. **Goal:** every important operation is observable with logs, traces, metrics.

## Requirements
1. Structured JSON logging (stdlib `logging` + a JSON formatter, or structlog): fields `ts, level,
   logger, msg, request_id, job_id, project_id, user_id (hashed), trace_id, span_id, duration_ms`.
   Request-ID middleware (accept inbound `X-Request-ID`, generate otherwise, return it); the ID is
   propagated into jobs and worker logs. Redaction filter: never log source code, tokens, secrets,
   prompts or LLM responses.
2. OpenTelemetry: SDK setup via env (`OTEL_EXPORTER_OTLP_ENDPOINT`, sampler ratio, resource
   attributes incl. service.name api|worker). Auto-instrument FastAPI, SQLAlchemy, httpx. Manual
   spans (names fixed, documented): `ingest`, `index`, `graph.build`, `impact.analyze`,
   `breakage.detect`, `tests.discover`, `retrieval.search`, `llm.call`, `patch.validate`,
   `tests.run`, `notify.dispatch`. Trace context propagates from API request to the job (store
   traceparent in the job row) so one trace covers API -> worker. Span attributes carry counts and
   sizes, never code.
3. Prometheus `/metrics` (separate port option; auth-exempt but not exposed via Ingress): request
   count/latency histogram by route template and status; job duration/queue wait/queue depth by kind;
   `index_duration_seconds`, `graph_nodes`, `graph_edges`, `unresolved_call_ratio`,
   `impacted_entities`, `breaks_count`, `retrieval_latency_seconds`, `llm_tokens_total{direction}`,
   `llm_latency_seconds`, `llm_cost_usd_total`, `cache_hit_ratio` (counters for hits/misses),
   `patch_validation_failures_total{reason}`, `tests_run_total{outcome}`, `test_pass_ratio`,
   `notifications_sent_total{channel,outcome}`, `rate_limited_total`. Use bounded label sets
   (no project ids as labels). Worker exposes its own metrics endpoint.
4. Multiprocess-safe configuration documented; metrics catalogue in `docs/TELEMETRY.md` (name,
   type, labels, meaning, example PromQL).
5. Health: `/api/v1/health` (liveness, cheap), `/api/v1/health/ready` (DB, migrations at head,
   storage writable, worker heartbeat recent in external mode).

## Tests
Scrape `/metrics` after a full flow (fake LLM) and assert every metric above exists with plausible
values; in-memory span exporter proves span names and parent/child order incl. API->job link;
logs are valid JSON with matching request_id across API and job; redaction test (code and secrets
absent); label-cardinality test (no unbounded labels); readiness flips on DB/migration failure.

## Acceptance
Full suites green; `docs/TELEMETRY.md` complete.
