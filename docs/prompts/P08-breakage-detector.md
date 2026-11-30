# P08 - Required-edit (breakage) detector

**Depends on:** P06. **Goal:** classify every call site of a changed symbol as BREAKS,
NEEDS_REVIEW or SAFE with machine-readable reasons.

## Requirements
1. `engine/breakage.py`. Inputs: atomic changes, baseline/working indexes, graph with call-site
   evidence. For each `signature_changed` or `deleted`/`renamed`/`moved` symbol inspect every
   call site by re-parsing the caller file with `ast` and locating the `Call` node at the
   evidence line/col.
2. Implement a faithful argument-binding algorithm (mirror Python semantics): positional-only,
   positional-or-keyword, keyword-only, defaults, `*args`, `**kwargs`, call-site `*x`/`**y`
   (unknown -> NEEDS_REVIEW with reason `dynamic_args`), bound methods (drop `self`/`cls`),
   `staticmethod`/`classmethod`, class instantiation -> `__init__`, `functools.partial`/
   decorators that alter signatures (unknown decorator -> NEEDS_REVIEW `signature_wrapped`).
3. Result per (changed symbol, call site): `severity`, `file`, `line`, `col`, `reason` as a
   pydantic discriminated union with kinds: `arity_mismatch{expected,got}`,
   `unknown_keyword{keyword,expected}`, `missing_required{names}`, `positional_only_violation`,
   `keyword_only_violation`, `callee_deleted`, `callee_renamed{new_name}`, `import_broken`
   (the `from m import name` line for deleted/renamed names), `default_changed{param,old,new}`
   (NEEDS_REVIEW when the call relies on the default), `return_annotation_changed`,
   `body_changed`, `override_signature_mismatch` (subclass override incompatible with base),
   `signature_compatible` (SAFE), `dynamic_args`, `signature_wrapped`.
4. body_changed symbols -> callers NEEDS_REVIEW (reason `body_changed`); cosmetic/docstring-only
   -> SAFE and not propagated unless configured.
5. Aggregate per impacted item: worst severity, all reasons, all call sites; stable ordering.
6. JSON schema for reasons exported to `docs/schemas/breakage_reason.json` and tested.

## Tests
Table-driven binding tests (>=60 cases incl. every Python parameter kind), plus the five required
scenarios: added required param, removed param, renamed keyword, deleted function, body-only.
Also: added optional param -> SAFE; reordered params; *args/**kwargs callers; method vs static vs
class method; class init change; import broken; override mismatch; default change reliance.
DIFFERENTIAL TEST: for >=20 generated signature mutations on a fixture repo, run the real
fixture test-suite (subprocess, test-only) and assert: every BREAKS site corresponds to a real
failure at that call path, and every arity/keyword failure was flagged BREAKS. Report any
mismatch honestly in the report; do not tune the test to pass.

## Acceptance
Full suites green; schema file present and validated; differential test summary printed.
