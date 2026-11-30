# P19 - GitHub Action and automated fix PR

**Depends on:** P18, P14. **Goal:** PR integration that is safe by default.

## Requirements
1. `.github/workflows/ripplegraph.yml` on `pull_request` (NEVER `pull_request_target`): checkout
   with `fetch-depth: 0`, install the CLI, run analyze base...head, upload the JSON report as an
   artifact, post/update ONE sticky PR comment (hidden marker), set a commit status/check from the
   gate. Permissions at job level: `contents: read`, `pull-requests: write` (and `checks: write`
   only if used). Actions pinned to full commit SHAs with a comment of the version.
2. Fork PRs: run read-only analysis without secrets and without LLM; post results via the
   workflow summary instead of a comment when the token is read-only.
3. Reusable composite action `action.yml` at repo root (inputs: base, head, fail-on, llm, config).
4. Optional SARIF upload (`security-events: write`) behind an input.
5. Fix-PR automation (Sweep-style) in a separate workflow triggered by a label
   (`ripplegraph-fix`) or `workflow_dispatch`: run analysis + suggestions with the provider key from
   secrets, validate patches (apply cleanly, `ast.parse`, affected tests pass in the runner), then
   push a NEW branch and open a PR targeting the PR branch; never push to the PR branch directly;
   include the analysis summary and per-patch rationale; refuse when validation fails.
6. Concurrency groups cancel superseded runs; timeouts on all jobs; no secrets in logs.
7. `docs/GITHUB.md` describing setup, permissions, fork behaviour, and security model.

## Tests
`actionlint` and `zizmor` (or equivalent) clean; unit tests for the comment-upsert script (marker
logic, truncation at GitHub's body limit); an integration test using `act` or a throwaway sandbox
repo (document how you ran it; if impossible, state it was not run and provide the manual steps).

## Acceptance
Two pushes to a PR produce exactly one updated comment; fork PR run shows no secret access;
fix-PR diff equals only the accepted patches.
