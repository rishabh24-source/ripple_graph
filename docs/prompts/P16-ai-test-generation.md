# P16 - AI test generation for uncovered changes

**Depends on:** P15, P13. **Goal:** close test gaps with validated, non-vacuous generated tests.

## Requirements
1. For changed symbols with no covering affected test (test gap), prompt the LLM with the symbol
   code, signature, docstring, callers' usage examples (from evidence) and existing test style
   samples from the repo. Output must be a pytest file (pydantic-validated) placed under the
   repo's test dir conventions.
2. Validation pipeline (all must pass or the test is discarded with reason): parses; collects with
   pytest; passes on the NEW code; at least one mutant of the changed symbol (from the P11
   mutator) is killed by it (mutation check); not vacuous (no `assert True`, has >= 1 assertion
   referencing the symbol's result or side effect); deterministic over 3 runs; no network/file
   writes outside tmp; runs under the sandbox runner.
3. Store as suggestions of kind `test`; Accept adds the file to the working copy; the next
   analysis shows the test gap term reduced and the test in `affected_tests`.
4. Metrics recorded: acceptance rate, mutation-kill rate, tokens, latency, cost.

## Tests
Scripted provider returning (a) a good test (accepted), (b) vacuous test (rejected), (c) failing
test (rejected), (d) flaky test (rejected), (e) test importing the network (rejected); after accept,
the gap closes in the analysis. Playwright flow for the UI card.

## Acceptance
Full suites green; one live-model run (if a provider is available) documented in `docs/LLM_SMOKE.md`.
