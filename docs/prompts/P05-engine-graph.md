# P05 — Pure analysis engine, revision diffs and graph v2
**Sources:** original P05 + P06. **Depends on:** P03.

Build the deterministic Python AST analysis core. Preserve existing APIs through adapters where practical.

## Engine and revision indexing
- Create `backend/app/engine/` with typed/pydantic models, indexer, change extraction and graph/impact modules. Enforce engine purity: no FastAPI, SQLAlchemy or `app.config` imports.
- Index both baseline and working revisions using safe temporary trees or in-memory sources. Reuse unchanged file records by content hash; store per revision using P01 storage conventions; record parse errors without aborting.
- Track symbol signature (all Python parameter kinds/defaults/annotations), decorators, return annotation, bases, class statements, semantic body hash (ignore docstrings/positions), and full hash.
- Emit deterministic atomic changes: added, deleted, body/signature changed (with exact parameter/default/kind/annotation differences), bases changed, docstring-only, cosmetic, renamed and moved. Use one-to-one similarity matching for rename/move; avoid ambiguous same-body mispairing.
- Map deleted lines to baseline symbols, added lines to working symbols, and out-of-symbol changes to module-level changes. Remove the old `start_line - 1` heuristic. Include `requires` relationships and `minimal_affecting_changes()` support.
- Add typed `AnalysisConfig` switches for deleted/module-level mapping, rename detection/threshold, cosmetic handling, max depth, inheritance/import edges and a stable config hash. Keep `/analyze-diff` working but deprecated.

## Graph v2
- Every edge carries relation, confidence, resolution kind and source evidence. Centralize/document confidence defaults.
- Resolve imports/re-exports, `__all__`, star/conditional/TYPE_CHECKING imports; inheritance and C3 MRO; `self`/`cls`/`super`, overrides, constructors/dataclasses, typed receivers and conservative CHA fallback.
- Record dynamic/unresolved sites (`getattr`, dynamic imports, eval/exec, decorators, partial, string `mock.patch`) with reasons and unresolved ratios.
- Implement deterministic iterative reverse traversal over configurable CALLS/IMPORTS/INHERITS edges. Preserve all shortest-path evidence and separately track best-confidence path and shortest distance; handle cycles and max depth. Persist versioned graph data and use P02 GraphStore lazily.

## Tests / acceptance
Exact tests for every change class and parameter difference; rename/move ambiguity, nested/async/decorated/class/module edits, deleted files, syntax errors, config switches, determinism and incremental re-indexing. Graph fixtures must cover each resolution kind, MRO/diamonds, dynamic sites, multiple evidence paths, cycles and old CALLS-only equivalence. Add engine import-purity test and a measured synthetic 100k-LOC graph benchmark with a generous regression budget. Full backend/frontend suites and lint pass; graph summary exposes edge/resolution counts and unresolved ratios.
