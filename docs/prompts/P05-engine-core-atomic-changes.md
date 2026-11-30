# P05 - Engine core: revisions, baseline index, atomic changes

**Depends on:** P03. **Goal:** Chianti-style atomic change extraction on real ASTs of both versions.

## Context
`impact/symbol_mapper.py` maps only ADDED lines to the smallest enclosing symbol of the CURRENT
index; deleted lines are "unmapped"; it has a questionable `line == start_line - 1` heuristic;
no signature/body/rename detection. `index_repository` indexes only the working copy.

## Requirements
1. Create package `backend/app/engine/` (pure: no FastAPI/SQLAlchemy/app.config imports; an
   import-lint test enforces this). Move/wrap indexing, graph, impact logic behind it over time;
   in this prompt create `engine/indexer.py`, `engine/changes.py`, `engine/models.py`
   (pydantic).
2. Index BOTH revisions: baseline (`git archive`/`git show` of the baseline ref into a temp dir
   or in-memory sources) and working. Incremental: re-parse only files whose content hash
   changed since the last index of that project; reuse unchanged file records. Store under the
   P01 layout per revision fingerprint. Record per-file parse errors (do not abort).
3. Per symbol store: normalised signature (posonly, args, defaults, vararg, kwonly, kwarg,
   annotations as text), decorators, return annotation, `body_hash` = hash of `ast.dump` of the
   body with docstring removed and positions stripped (so comment/format-only edits do NOT
   change it), `full_hash` including docstring, bases for classes, class-level statements hash.
4. `engine/changes.py`: given baseline index, working index and the two source trees, emit
   atomic changes (pydantic): `added`, `deleted`, `body_changed`, `signature_changed` (with the
   exact sub-differences: params added/removed/renamed/reordered, default changed, kind changed,
   annotation changed, return annotation changed, decorators changed), `bases_changed` (classes),
   `docstring_only`, `cosmetic` (no semantic change: formatting/comments), `renamed`/`moved`
   (delete+add pair with normalised-AST similarity >= `rename_threshold`, same-file rename and
   cross-file move; one-to-one matching using best-score assignment, deterministic).
   Symbol identity across revisions is by qualified name, falling back to similarity matching.
5. Line mapping: added lines map to working symbols; deleted lines map to BASELINE symbols;
   lines outside any symbol map to the module (`module_level` change with the changed lines);
   decorators/signature lines belong to the symbol. Remove the `start_line - 1` heuristic.
6. Chianti prerequisites: each atomic change lists `requires` (e.g. `body_changed(f)` requires
   `added(f)` if f is new; method change requires `added(class)` if the class is new). Provide
   `minimal_affecting_changes(target)` plumbing for P09.
7. `AnalysisConfig` (pydantic) with `map_deleted_lines`, `map_module_level`, `detect_renames`,
   `rename_threshold`, `treat_cosmetic_as_change` (default false), `max_depth`,
   `use_inherits_edges`, `use_imports_edges`. Include `config_hash()` for caching.
8. Keep the old `/analyze-diff` endpoint working (mark deprecated in OpenAPI).

## Tests (one per behaviour, exact assertions on the emitted records)
added/deleted/body/signature (each sub-difference), bases_changed, docstring_only, cosmetic
(reformatted function, comment edit), rename with small body edit, move across files, two
same-body functions (no mis-pairing), nested functions, async, decorated, class with methods,
module-level edit, whole-file deletion, new file, syntax-error file (recorded, not fatal),
config switches, determinism (shuffle file order -> identical output), incremental reindex parses
only changed files (spy), import-purity test for `app/engine`.

## Acceptance
Full suites green; `python -m app.engine.changes --help` style dev CLI prints changes for a repo
dir and a baseline ref (used by later prompts for debugging).
