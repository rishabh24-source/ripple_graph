# P26 - Observability stack on Kubernetes

**Depends on:** P23, P25. **Goal:** telemetry is collected, visualised and alertable in-cluster.

## Requirements
1. Manifests (kustomize component `k8s/components/observability`): OpenTelemetry Collector (OTLP
   gRPC/HTTP receivers; traces -> Tempo (or Jaeger); metrics via Prometheus exporter/remote
   write; logs optional -> Loki with Promtail/Alloy), Prometheus with scrape configs
   (ServiceMonitor-free static or annotation discovery; api, worker, collector, KEDA, ingress),
   recording rules and alert rules, Tempo, Grafana.
2. Grafana provisioned from ConfigMaps: datasources (Prometheus, Tempo, Loki) with trace-to-logs
   and exemplars; dashboards as JSON committed to the repo: (a) API (RED), (b) Jobs/queue/worker
   saturation, (c) Analysis quality (graph size, unresolved ratio, impacted entities, BREAKS),
   (d) LLM (tokens, latency, cost, cache hit rate, validation failures), (e) Retrieval, (f) Tests
   (run/pass rate), (g) Autoscaling (replicas vs queue depth/CPU), (h) Notifications.
   Every metric from `docs/TELEMETRY.md` appears on at least one panel; dashboard JSON validated
   in CI (schema + PromQL parse via `promtool`/`promql-parser`).
3. Alert rules with `promtool test rules` unit tests: high BREAKS rate, queue backlog age, LLM error
   rate, patch-validation failure rate, readiness failing, HPA at max, DB connection errors.
4. Resource requests/limits, retention settings, PVCs, NetworkPolicy allowances for scraping.
5. `docs/OBSERVABILITY.md`: exact `kubectl port-forward` commands/URLs, default credentials handling
   (secret), how to follow one trace from request to worker, and screenshots captured by script.

## Acceptance (on kind)
- All observability pods Ready; Prometheus targets `up == 1` for api, worker, collector.
- Run a full demo flow; Grafana API shows dashboards provisioned; panels return data
  (script queries each panel's PromQL and asserts non-empty for the demo window).
- A trace for one analysis spans API and worker with all span names from P23.
- Force failures to fire an alert; record evidence (alert state output).
- `promtool check rules` and `promtool test rules` pass in CI.
