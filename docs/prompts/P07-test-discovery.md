# P07 - Test discovery and affected tests

**Depends on:** P06. **Goal:** recommend the exact subset of tests to run, with reasons and evidence.

## Requirements
1. `engine/test_discovery.py` (fills `indexing/test_discovery.py` placeholder via re-export):
   discover pytest and unittest tests: `test_*.py`/`*_test.py`, `Test*` classes without
   `__init__`, `unittest.TestCase` methods, nested classes, `pytest.mark.parametrize` (expand
   ids statically when arguments are literals; otherwise one entry flagged `parametrized_dynamic`
   whose id is the base node id), `conftest.py` hierarchy, fixtures (scope, autouse, overriding
   by nearest conftest, fixtures using other fixtures, `usefixtures`, `request.getfixturevalue`
   literal), `setUp/tearDown/setUpClass`, `pytest.ini/pyproject/tox.ini` `testpaths`/`python_files`
   respected.
2. Test nodes in the graph (`node_type=test`) with valid pytest node ids
   (`path::Class::test[param]`). Edges: test -> symbols it calls/imports/patches, test -> fixture
   -> symbols, test file -> imported modules. Each edge carries resolution kind + evidence.
3. Affected tests = tests reachable (reverse traversal) from changed atomic symbols within depth,
   plus module-level policy: tests of files importing a changed module when the change is
   module-level. Each result: `{test_id, file, line, reason (calls|imports|fixture|inherits|
   patch_string|module_level|test_itself_changed), distance, confidence, path, evidence}`.
   Changed test files/functions themselves are always selected.
4. Optional dynamic layer: `engine/coverage_map.py` parses coverage.py data with dynamic contexts
   (`dynamic_context = test_function`) into `{test_id: {symbol_ids}}`, cached per revision. Provide
   `selection_mode = static | dynamic | hybrid` (hybrid = union; dynamic-only when a map exists
   for the baseline). Do not run tests here (that is P15).
5. A selection must be reproducible with `pytest <ids>`: provide a function that builds the
   command line and handles ids with brackets/spaces safely.

## Tests
Fixture repo (>=12 tests: parametrized, class-based, unittest, fixture chain across conftest,
autouse fixture, mock.patch string target) asserting the exact expected discovered id list
(validated against real `pytest --collect-only -q` in a test that runs it); each reason type;
unrelated tests never selected; selection reduces suite size on the fixture; coverage-map parser
on a committed small coverage database; hybrid behaviour.

## Acceptance
Full suites green; analysis response includes `affected_tests` with non-empty evidence for every
entry; discovered ids equal `pytest --collect-only` on the fixture repo.
