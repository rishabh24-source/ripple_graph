# P13 — CLI and GitHub PR integration
**Sources:** original P18 + P19. **Depends on:** P07 and P11.

## CLI
- Package a `ripplegraph` console command and `python -m ripplegraph`; library mode calls the pure engine without FastAPI/DB.
- Implement `analyze` for base/head refs and uncommitted worktrees, Markdown/JSON/SARIF output, config file + env overrides, depth/test-selection/LLM options and fail-on policy. Never modify the user's working tree.
- Define exit codes: 0 GO, 1 REVIEW when requested, 2 NO_GO, 3 usage/internal error. Add `tests`, `explain` and optional remote `server` mode using P14 API tokens.
- Add TOML config, reuse Markdown reporting, validate SARIF 2.1.0, progress to stderr and results only to stdout.

## GitHub
- Add `pull_request` workflow (never `pull_request_target`), full history checkout, run CLI, upload report, update one sticky comment and publish gate status/check. Use minimum permissions, pin Actions to full SHAs and set timeouts/concurrency.
- Fork PRs run read-only without secrets or LLM; use workflow summary when comment permission is unavailable.
- Add reusable composite action, optional SARIF upload, and separate opt-in fix-PR workflow. Fix automation must validate patch scope, apply, AST-parse and run affected tests before pushing a new branch and opening a PR; never push to contributor branch.
- Document permissions, fork behavior and security.

## Tests / acceptance
Temp git repos test change types, exit codes, JSON/SARIF schemas, uncommitted worktree and unchanged user tree; clean-venv install and pipeable test IDs. Test comment upsert/truncation. Run actionlint and zizmor; use `act` or sandbox integration if available, otherwise document manual verification. Verify two PR pushes update one comment and fork jobs receive no secrets.
