# P15 — Product UX completion and telemetry
**Sources:** original P22 + P23. **Depends on:** P07, P11, P14.

## Product UX
- Complete auth/session flows, protected routes, user menu and API-token management.
- Dashboard supports project search/sort/status/last gate/storage/delete and ZIP/Git import with progress and validation.
- Add guided onboarding/sample project and Index → Edit → Analyze → Suggest → Test checklist.
- Settings cover LLM provider/privacy/local-only mode, analysis/gate policy, notification rules/webhooks and retention.
- Global job tray supports progress/cancel/retry. Add loading/error/offline states and actionable messages.
- Paginate/virtualize large trees/symbol lists; lazy-expand graph. Measure 5,000-node UI responsiveness.
- Keyboard-only workflow, focus/ARIA/reduced-motion/WCAG AA, tablet layout. Use runtime `/config.json`; no secrets in frontend bundle; CSP-compatible.

## Telemetry
- Structured JSON logs with request/job/project IDs and hashed user IDs; propagate request ID into jobs. Redact source, prompts, responses, tokens and secrets.
- Configure OpenTelemetry SDK/exporter, FastAPI/SQLAlchemy/httpx instrumentation and documented spans. Propagate trace context API→job→worker.
- Expose bounded-cardinality Prometheus metrics for API, jobs, graph/impact, retrieval/LLM, patch validation, tests, notifications and rate limits; worker has its own metrics endpoint.
- Add liveness/readiness endpoints; readiness checks DB, migrations, storage and external-worker heartbeat. Document metric catalogue and example PromQL.

## Tests / acceptance
Playwright full journey for two isolated users; axe on all pages; component/form tests; measure large-graph responsiveness. Scrape metrics after a full fake-LLM flow, assert key metrics/spans, verify API→worker trace linkage, JSON logs/request IDs, redaction and bounded labels. Readiness must fail on DB/migration failure. Full frontend/backend suites pass; docs include user guide and telemetry catalogue.
