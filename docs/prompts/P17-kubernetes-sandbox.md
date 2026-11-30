# P17 — Kubernetes deployment, autoscaling and isolated test Jobs
**Source:** original P25. **Depends on:** P16 and P10. Verify on kind; do not claim unrun behavior.

## Requirements
- Kustomize base + kind/prod-example overlays: namespace, least-privilege service accounts, API/worker/frontend deployments/services, ingress, config/secret templates, kind PostgreSQL and production managed-DB guidance, storage PVCs.
- Document shared project storage: RWO only for single-node kind; production multi-node needs RWX or object storage. Fail fast on unsupported RWO multi-node configuration.
- Run migrations with a one-shot job/advisory lock; API/worker readiness waits for DB and current migrations. Add startup/liveness/readiness probes, resource limits, PDBs, non-root/read-only/security contexts, topology spread and graceful worker drain.
- HPA for API; queue-depth worker scaling using KEDA, with documented CPU fallback. Install metrics-server/KEDA in kind scripts.
- Default-deny NetworkPolicies. Allow only required ingress, frontend→API, API/worker→DB/DNS, metrics scraping and controlled LLM egress. Install Calico/Cilium because kindnet does not enforce policies; prove enforcement.
- Implement `KubernetesJobRunner` for one isolated Job per test run. Non-root, no service-account token, read-only filesystem, no network/DNS, resource/deadline/TTL limits, read-only per-run snapshot, JUnit output via logs. Backend RBAC limited to jobs/pods/logs. `RUNNER=k8s` selects it; local runner refuses production.
- Add kind up/down/verify scripts and exact deployment instructions.

## Tests / acceptance
On kind: strict kubeconform and kube-linter/kubesec; all pods ready and UI/e2e work; prove network policy and sandbox isolation; prove sandbox deadline and results match local runner schema; queue 100 jobs and verify worker autoscaling; verify API HPA under load. Kill API/worker pods mid-work and verify no data loss/job completion. Include command output/evidence; unrun checks remain TODO.
