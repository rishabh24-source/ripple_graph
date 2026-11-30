# P00 - Tooling, CI, lint, coverage floor

**Depends on:** nothing. **Goal:** a trustworthy safety net before any feature work.

## Context
Backend has 26 passing tests, ~57% branch coverage, and `ruff` reports violations under a sensible
rule set. Frontend `npm run lint` reports hook-order errors in `DependencyGraph.tsx`
(`InspectorPanel` calls `useMemo` after an early `return null`) plus set-state-in-effect warnings.

## Requirements
1. Add `backend/ruff.toml` (py312, line length 100, rules E4,E7,E9,F,I,B,UP; ignore B008 for
   FastAPI defaults). Fix every violation properly (use `raise ... from err` inside except
   blocks; do not blanket-ignore). Do not change behaviour.
2. Add `backend/requirements-dev.txt` (`-r requirements.txt`, pytest-cov, ruff) and
   `backend/.coveragerc` with branch coverage and `fail_under` set to the measured value rounded
   DOWN to an integer. Never lower it later.
3. Fix the frontend hook-order bug: hooks must run before any early return. Fix the remaining
   lint warnings where a correct fix is clear (derive state during render; add real hook
   dependencies). If a warning is a deliberate pattern, add a one-line justified suppression.
4. Add a root `Makefile` (install, test, cov, lint, fmt, run-backend, run-frontend) that works on
   Linux/macOS; document the equivalent commands for Windows PowerShell in `docs/DEV.md`.
5. Add `.github/workflows/ci.yml`: on push and pull_request, least-privilege permissions
   (`contents: read`), concurrency cancel, backend job (Python 3.12, pip cache, ruff, pytest with
   coverage floor) and frontend job (Node 22, npm ci, lint, build). Pin actions by major version.
6. Add `docs/STATUS.md` (table of P00-P29, all `todo` except P00) and `docs/DEV.md`.
7. Add `.editorconfig` and `.gitattributes` (`* text=auto eol=lf`; mark binaries).
8. Add pre-commit config (ruff, end-of-file-fixer, trailing-whitespace, detect-secrets baseline).

## Tests
No behaviour change: the existing 26 tests must pass unchanged. Add one smoke test that imports
every module under `app/` (catches broken imports in placeholder files).

## Acceptance
- `cd backend && ruff check app tests` -> clean
- `cd backend && python -m pytest -q --cov` -> all pass, coverage >= floor
- `cd frontend && npm ci && npm run lint && npm run build` -> 0 errors
- `make test lint` works; CI YAML passes `actionlint` if installed (otherwise state it was not run)

## Out of scope
Any feature work.
