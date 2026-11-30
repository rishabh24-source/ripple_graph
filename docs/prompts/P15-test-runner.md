# P15 - Test runner (local sandbox) for affected tests

**Depends on:** P09. **Goal:** run only the affected tests and report pass/fail per test.

## Requirements
1. `app/runner/` with a `TestRunner` protocol and `LocalSubprocessRunner`. Never run repository
   code inside the API/worker process. Production uses `KubernetesJobRunner` (implemented in P25);
   mark prominently in code and docs: `LocalSubprocessRunner IS NOT A SECURITY BOUNDARY - dev only`
   and refuse to run when `ENVIRONMENT=prod` unless explicitly overridden.
2. Run in a fresh temp copy of the working tree (never the original), scrubbed environment
   (allow-list), new process group, wall-clock timeout (kill the whole group), output size caps,
   memory limit via `resource.setrlimit` where available (guarded on Windows), `-p no:cacheprovider`,
   `--junitxml`, `-o addopts=`, network blocking where possible (e.g. a `sitecustomize`/pytest
   plugin that patches `socket.connect`), no inherited secrets.
3. Dependencies: optional `prepare` phase creating a venv and installing the project's
   requirements (network ON only in this phase), cached by requirements hash; the run phase is
   offline. Document the limitation for projects with unusual build steps.
4. Parse JUnit XML into per-test results `{test_id, outcome pass|fail|error|skipped|timeout,
   duration, message_tail}`; map ids back to the selected `affected_tests`; tests that did not run
   are reported as `not_run`.
5. API: `POST /projects/{id}/tests/run` (job; body: ids or "affected from analysis N"),
   `GET /test-runs/{id}`; store results; run result feeds the gate (fail -> NO_GO reason).
6. Compare before/after: optionally run the same selection on the baseline to label failures as
   `new_failure` vs `pre_existing`.

## Tests
Passing/failing/erroring/skipped tests; timeout kills a sleeping test and its children;
memory-limit test (POSIX); env scrub (secret env var invisible to tests); original tree unchanged
(hash compare); only selected ids executed (junit proof); network attempt fails; output cap;
prod refusal; pre-existing vs new failure labelling.

## Acceptance
Full suites green; the e2e demo runs affected tests for the fixture and shows pass/fail per test.
