# P19 — CI/CD, supply chain, kind e2e and database recovery
**Source:** original P27. **Depends on:** P16–P18.

## Requirements
- Extend CI; add image build/publish workflow for API/frontend/sandbox using buildx/cache, SHA+semver tags, GHCR, SBOM, provenance and Trivy scan. Optional cosign signing.
- Add kind e2e workflow: provision kind with required CNI/ingress/KEDA/metrics-server, deploy, run verification + Playwright and upload logs/traces/screenshots.
- Add release workflow and manually approved deploy workflow with rollout verification and rollback. Use OIDC or protected kubeconfig secret.
- Add Dependabot, CODEOWNERS, issue/PR templates, gitleaks, pre-commit parity, branch protection guidance; run actionlint and zizmor.
- Add PostgreSQL backup CronJob, restore script and tested backup→destroy→restore drill on kind. Document S3 target.
- Verify rolling API update under load with zero failed requests; add single version source exposed by API and UI.

## Tests / acceptance
All relevant workflows pass on PR; kind e2e and restore drill succeed; rolling update has zero failed requests. Upload artifacts and link actual workflow runs. If CI or kind cannot run, state exactly what was not verified and provide commands. No fabricated success claims.
