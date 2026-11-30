# P27 - CI/CD, supply chain, kind end-to-end, backups

**Depends on:** P25, P26. **Goal:** every merge is built, scanned, deployed to a throwaway cluster
and proven; production deployment is scripted.

## Requirements
1. Workflows: `ci.yml` (existing, extend), `images.yml` (build api/frontend/sandbox images with
   buildx + cache, tags: git SHA and semver, push to GHCR on main/tags, SBOM via syft, provenance
   attestations, Trivy scan fail on HIGH/CRITICAL with documented ignores, cosign signing optional),
   `e2e-kind.yml` (create kind cluster with Calico, install KEDA/metrics-server/ingress, load or pull
   images, deploy overlay, run `scripts/kind_verify.sh` + Playwright e2e, upload logs/traces/
   screenshots as artifacts), `release.yml` (tag -> release notes, images, kustomize bundle),
   `deploy.yml` (manual `workflow_dispatch` with environment approval: `kustomize edit set image` +
   `kubectl apply`, rollout status, automatic rollback on failure; uses OIDC or kubeconfig secret).
2. Repo hygiene: Dependabot (pip, npm, actions, docker), CODEOWNERS, issue/PR templates,
   secret scanning config (gitleaks in CI), pre-commit parity with CI, branch-protection checklist.
3. Database backup/restore: `CronJob` running `pg_dump` to a PVC (and documented S3 target),
   `scripts/restore.sh`, and a tested restore drill: backup -> destroy DB -> restore -> app works
   (this runs in the kind workflow).
4. Zero-downtime rollout verification: rolling update of api under load shows no failed requests
   (k6 check) - script + result artifact.
5. Versioning: single source of truth for version, exposed at `/api/v1/version` and in the UI footer.

## Acceptance
All workflows pass on a PR (link run URLs or paste local `act`/`kind` evidence if remote CI is
unavailable and say which); restore drill passes; rollout under load has 0 failed requests;
workflow files pass `actionlint` and `zizmor`.
