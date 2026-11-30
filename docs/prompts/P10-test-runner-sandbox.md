# P10 — Isolated affected-test execution
**Source:** original P15. **Depends on:** P07.

Implement `TestRunner` protocol and a development-only `LocalSubprocessRunner`. Repository code must never execute inside the API or worker process. Clearly state that the local runner is NOT a production security boundary and refuse it in production unless explicitly overridden; P17 Kubernetes runner is the production path.

## Requirements
- Run tests in a fresh temporary copy, never the working tree. Use an environment allow-list, new process group, wall-clock timeout that kills children, output caps, guarded memory limits, no pytest cache, and JUnit XML.
- Block network where practical; do not inherit secrets. Optional dependency preparation may use network in a separate phase; actual test execution is offline. Cache prepared environments by requirements hash.
- Parse JUnit into per-test pass/fail/error/skipped/timeout results and report selected tests that did not run as `not_run`.
- Add job-based API to run explicit IDs or tests affected by an analysis; persist results. A failed test feeds NO_GO. Optionally run same selection on baseline to distinguish pre-existing from new failures.

## Tests / acceptance
Test all result states, timeout kills children, memory limit where supported, secret env scrub, original-tree hash unchanged, selected IDs only, network attempt blocked, output cap, production refusal and baseline comparison. Full suites pass. Document platform limitations honestly, especially Windows-specific resource/network controls.
