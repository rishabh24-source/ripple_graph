# P04 — Frontend foundation and editing workflow
**Source:** original P04. **Depends on:** P02 and P03.

Improve the existing React 19/Vite/TypeScript frontend without replacing working features.

## Build
- Add Vitest + Testing Library and Playwright. E2E must start a real backend against temporary storage and a seeded small repository.
- Create a typed API client with one request helper, typed `ApiError`, abort support, and TanStack Query. Generate TypeScript API types from FastAPI OpenAPI; commit them and add a CI stale-types check.
- Add route-level code splitting, lazy-load Monaco/React Flow, app error boundary, toast system, and a global job-progress tray.
- Complete Monaco editing in ProjectExplorer: save with `base_sha256`, Ctrl/Cmd+S, dirty-state/navigation guard, 409 conflict handling (reload/overwrite/diff), create/delete/revert.
- Add A/M/D Changes panel from `GET /changes`; open baseline-vs-working diff; refresh after edits; support reset-baseline and compare-with-ZIP.
- Ensure keyboard navigation, visible focus, and ARIA labels.

## Tests / acceptance
Test API errors/abort, editor save/conflict, and the real flow: edit → save → Changes shows file → diff shows edit → revert clears it; verify persistence after reload. Add an axe check with no serious violations.
Run frontend lint, build, unit tests and Playwright e2e; run backend tests too. Record main bundle size before/after and ensure the large graph/editor libraries are split into lazy chunks. Do not mark complete if e2e was not actually run.
