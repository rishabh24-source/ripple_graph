# P28 - Load, autoscaling proof, resilience, security review

**Depends on:** P27. **Goal:** evidence the system holds up, scales and resists abuse.

## Requirements
1. Load tests (k6 or Locust, committed in `loadtest/`): realistic mix (upload, index job, edit,
   analyze, report, notifications SSE). Scenarios: baseline, ramp, spike, soak (>= 1 h), large
   repository (>= 50k LOC) analysis. Record p50/p95/p99, error rate, max replicas, queue wait,
   memory per worker. Save CSVs to `experiments/results/loadtest/` and a summary in `docs/PERF.md`.
2. Fix measured hotspots (profile with py-spy/cProfile): graph build/load, JSON IO, N+1 queries,
   memory spikes (stream large files; avoid loading whole graphs per request), indices on hot
   queries. Show before/after numbers. Define and enforce performance budgets in CI (smoke-level).
3. Resilience (chaos script on kind): kill api/worker/postgres pods, partition network briefly,
   fill storage to 90%, expire LLM keys, make the LLM provider time out. Expected: graceful
   degradation (deterministic results still returned), no data loss, clear user errors, alerts fire.
4. Security review: threat model (STRIDE) in `docs/THREAT_MODEL.md`; run Bandit, pip-audit,
   npm audit, Trivy, ZAP baseline scan against the kind deployment; fuzz the zip/diff/patch parsers
   (Hypothesis) for crashes and path escapes; verify sandbox escape attempts fail (write to host path,
   reach metadata IP 169.254.169.254, read service-account token, fork bomb is contained);
   verify prompt-injection test corpus cannot produce out-of-list patches. Fix findings or document
   accepted risks with justification.
5. Capacity guide in `docs/OPERATIONS.md`: sizing rules of thumb derived from the measurements.

## Acceptance
Artifacts (CSVs, reports) committed; every high/critical finding fixed or formally accepted; budgets
enforced in CI; chaos script passes on kind.
