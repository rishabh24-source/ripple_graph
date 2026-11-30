# P06 — Affected-test discovery and breakage detection
**Sources:** original P07 + P08. **Depends on:** P05.

## Test discovery
- Discover pytest and unittest tests, including parametrization (expand literal IDs; flag dynamic IDs), classes/nested classes, `unittest.TestCase`, `conftest.py` fixture chains/scopes/autouse/overrides, `usefixtures`, literal `getfixturevalue`, setup/teardown methods, and configured test paths/patterns.
- Add test nodes and evidence edges to symbols, fixtures and imported modules. Select tests by reverse reachability from atomic changes, with module-level import policy; always include changed tests. Return test id, reason, distance, confidence, path and evidence.
- Support static, coverage.py dynamic-context and hybrid selection. Cache coverage maps by revision. Do not execute tests in this phase. Produce safe, reproducible pytest node-id commands.

## Breakage detection
- For changed/deleted/renamed/moved/signature-changed symbols, reparse callers and bind call arguments using Python semantics: positional-only, defaults, varargs, keyword-only, kwargs, `*`/`**`, methods/classmethods/staticmethods, constructors and partials.
- Unknown dynamic arguments or signature-wrapping decorators become NEEDS_REVIEW, not guessed SAFE.
- Classify every call site as BREAKS, NEEDS_REVIEW or SAFE with typed machine-readable reasons (arity, missing/unknown keyword, deleted/renamed callee, import break, positional/keyword-only violations, default/return/body changes, override mismatch, dynamic args/wrapped signature).
- Body changes make callers NEEDS_REVIEW; cosmetic/docstring-only changes do not propagate by default. Aggregate worst severity, all reasons and call sites deterministically. Export and validate a JSON schema.

## Tests / acceptance
Use a fixture with parametrized/class/unittest tests, fixture chains, autouse fixtures and string patch targets; discovered IDs must match real `pytest --collect-only`. Assert every selection reason and that unrelated tests are not selected. Add >=60 table-driven call-binding cases plus required add/remove/rename/delete/body-only scenarios, and a differential mutation test that compares BREAKS findings with actual fixture test failures. Report mismatches honestly. Full suites pass and every affected test has evidence.
