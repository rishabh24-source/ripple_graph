# P20 — Performance, resilience and security hardening
**Source:** original P28. **Depends on:** P19.

## Requirements
- Add realistic k6/Locust scenarios for upload, indexing, edit, analyze, reports and notification SSE: baseline, ramp, spike, ≥1-hour soak and large-repo run (target ≥50k LOC). Record p50/p95/p99, errors, replicas, queue wait and worker memory as raw CSV plus `docs/PERF.md`.
- Profile actual hotspots (graph build/load, JSON I/O, N+1 queries, memory) and optimize based on evidence. Record before/after measurements and enforce smoke-level CI budgets.
- Add kind chaos tests: kill API/worker/Postgres, brief network partition, storage pressure, LLM key failure/timeout. Expect no data loss, clear errors, deterministic fallback where possible and alerts.
- Create STRIDE threat model. Run Bandit, pip-audit, npm audit, Trivy and ZAP baseline. Fuzz ZIP/diff/patch parsers for crashes/path escapes; test sandbox boundaries (host paths, metadata IP, service-account token, resource exhaustion); test prompt-injection corpus against patch allow-list.
- Fix HIGH/CRITICAL findings or record explicit accepted-risk rationale. Add operations capacity guide derived from measurements.

## Tests / acceptance
Commit real CSVs/reports and scripts; chaos suite passes on kind; performance budgets enforced; no unexplained HIGH/CRITICAL issues. Never invent measurements or claim a test passed if it was not run.
