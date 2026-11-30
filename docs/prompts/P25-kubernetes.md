# P25 - Kubernetes: manifests, sandbox Job, NetworkPolicy, autoscaling

**Depends on:** P24, P15. **Goal:** a complete kustomize deployment that works on kind and
documents production differences. Verify everything on a real kind cluster; do not guess.

## Requirements
1. `k8s/base` + overlays `kind` and `prod-example`. Namespace; ServiceAccounts (least privilege);
   Deployments: `api`, `worker`, `frontend`; Services; Ingress (ingress-nginx; kind overlay
   uses `extraPortMappings`); ConfigMap; Secret TEMPLATES (no real values; document sealed-secrets/
   external-secrets for prod); PostgreSQL (StatefulSet for kind; for prod document managed DB);
   PVCs for project storage and vector store. IMPORTANT storage note: api and worker share
   project files. On single-node kind a ReadWriteOnce PVC works; for multi-node production require
   a ReadWriteMany class (or move to object storage) - encode this as an overlay parameter and a
   documented limitation, and add a startup check that fails fast if two nodes are detected with RWO.
2. Migration: Job (Helm-hook style ordering via kustomize) or initContainer with an advisory lock;
   api/worker wait for DB and migrations (readiness).
3. Probes: startup, liveness `/api/v1/health`, readiness `/api/v1/health/ready`; resource
   requests/limits; PodDisruptionBudgets; `securityContext` (runAsNonRoot, readOnlyRootFilesystem
   with emptyDir for `/tmp`, drop ALL caps, seccompProfile RuntimeDefault, no privilege escalation);
   topology spread; graceful termination (preStop, terminationGracePeriodSeconds aligned with
   worker drain).
4. Autoscaling: HPA v2 on api (CPU + optionally requests/sec via Prometheus adapter or KEDA);
   workers scaled by queue depth using KEDA (`postgresql` scaler counting queued jobs, or
   Prometheus scaler on `jobs_queue_depth`); install steps for metrics-server and KEDA in the kind
   script; document fallbacks if KEDA is absent (HPA on worker CPU). Set sensible min/max,
   stabilisation windows.
5. NetworkPolicies: default-deny ingress and egress in the namespace; allow ingress-controller ->
   frontend/api; frontend -> api; api/worker -> postgres; api/worker -> DNS; egress to the LLM
   provider ONLY via CIDR/FQDN-capable policy (Cilium/Calico) or an egress proxy; observability
   scrape allowances. NOTE: kind's default CNI (kindnet) does NOT enforce NetworkPolicy - the kind
   config must disable it and install Calico or Cilium; verify enforcement with a test.
6. Sandbox test execution: implement `KubernetesJobRunner` (`app/runner/k8s.py`) creating one Job per
   run from a template: dedicated image (python + pytest + common deps), non-root, readOnlyRoot
   FS with emptyDir tmp, `automountServiceAccountToken: false`, resource limits,
   `activeDeadlineSeconds`, `ttlSecondsAfterFinished`, `restartPolicy: Never`, seccomp
   RuntimeDefault (optional gVisor RuntimeClass documented), label `ripplegraph/role=sandbox`
   with a deny-all NetworkPolicy (no DNS either). Project files go in via a read-only mount of a
   per-run snapshot subPath (written by the API beforehand), results return via pod logs (JUnit XML
   between markers) - the sandbox has no write access to shared storage and no credentials.
   The backend ServiceAccount gets a Role limited to jobs/pods/pods-log in its namespace.
   `RUNNER=k8s` switches implementations; `LocalSubprocessRunner` refuses in prod.
7. Scripts: `scripts/kind_up.sh` (cluster with Calico, ingress-nginx, metrics-server, KEDA, build
   and `kind load` images, apply overlay, wait), `scripts/kind_down.sh`, `scripts/kind_verify.sh`
   (assertions below). Exact commands in `docs/DEPLOY.md`.

## Tests / Acceptance (run on kind; paste outputs)
- `kubectl kustomize k8s/overlays/kind | kubeconform -strict -summary` passes; also `kube-linter` or
  `kubesec` clean (or justified exceptions).
- All pods Ready; UI reachable via ingress; e2e journey passes against the cluster.
- NetworkPolicy proof: from an api pod, a connection to an arbitrary public IP fails while DNS,
  Postgres succeed; from a sandbox pod every connection fails.
- Sandbox Job proof: cannot write outside tmp, cannot reach the API server (no token), is killed at
  its deadline; `RUNNER=k8s` returns per-test results identical in shape to the local runner.
- Autoscaling proof: queue 100 jobs -> worker replicas rise above min and fall back; api HPA scales
  under load (record `kubectl get hpa -w` excerpts to `experiments/results/scaling.csv`).
- Delete an api pod and a worker pod mid-work: no data loss, jobs complete.
