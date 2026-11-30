# P04 - Frontend foundation and editing UI

**Depends on:** P02, P03. **Goal:** a maintainable frontend base plus the editing workflow.

## Context
Frontend is React 19 + Vite + TypeScript with large page files (`DependencyGraph.tsx` ~47 KB,
`ProjectExplorer.tsx`, `ChangeAnalysis.tsx`) and a thin `services/api.ts`.

## Requirements
1. Test infrastructure: Vitest + Testing Library (unit/component), Playwright (e2e) with a
   fixture that starts a real backend on a temp storage dir and seeds a tiny repo.
2. API layer: typed client (`services/api/*.ts`), a single `request()` that throws a typed
   `ApiError {status, code, detail}`, abort support, and TanStack Query for caching/loading
   states. Generate TS types from the backend OpenAPI (`openapi-typescript`) and commit them;
   add an npm script and a CI check that fails if generated types are stale.
3. App shell: router with route-level code-splitting (Monaco and React Flow lazy-loaded to
   reduce the >500 kB chunk), error boundary, toast system, global job-progress tray.
4. Editing: make Monaco editable in `ProjectExplorer`; Save (Ctrl/Cmd+S) calls `PUT /file` with
   `base_sha256`; unsaved indicator, discard/guard on navigation, 409 conflict dialog
   (reload / overwrite / diff). New file, delete, revert actions with confirmation.
5. Changes panel: list A/M/D files with counts from `GET /changes`; clicking opens the Monaco
   diff editor (baseline vs working); refresh after each mutation; reset-baseline and
   compare-with-zip actions.
6. Accessibility: keyboard navigable tree and panels, visible focus, ARIA roles/labels.

## Tests
Vitest for api client and reducers; component tests for editor save/conflict; Playwright:
edit -> save -> Changes lists file -> diff shows edit -> revert clears; conflict flow; reload
persists. Add `@axe-core/playwright` check on the explorer page (no serious violations).

## Acceptance
`npm run lint && npm run build && npm run test && npm run e2e` pass; main bundle size reduced and
the new size recorded in the report; CI runs unit tests (e2e in a separate job).
