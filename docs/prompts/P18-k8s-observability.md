# P18 — Kubernetes observability stack
**Source:** original P26. **Depends on:** P15 and P17.

## Requirements
- Add Kustomize observability component: OpenTelemetry Collector, Tempo/Jaeger traces, Prometheus metrics, Grafana and optional Loki log collection. Configure scrape targets for API, worker, collector, KEDA and ingress.
- Provision Grafana datasources and version-controlled dashboards for API RED metrics, jobs/worker saturation, analysis quality, LLM, retrieval, tests, autoscaling and notifications. Every metric in `docs/TELEMETRY.md` must appear on a dashboard.
- Add alert rules for BREAKS rate, queue age, LLM errors, patch-validation failures, readiness, HPA max and DB errors. Unit-test alert rules with promtool.
- Configure resources, retention, PVCs and scrape NetworkPolicies. Document port-forwarding, secret handling, tracing API→worker and screenshots.

## Tests / acceptance
On kind, observability pods are ready and Prometheus targets are up. Run a full demo and verify dashboards have data and an API→worker trace contains expected spans. Trigger a test alert and capture evidence. Validate dashboard JSON and run `promtool check rules` plus `promtool test rules` in CI. Report any unrun check.
