# P11 — AI suggestions, validated patches and generated tests
**Sources:** original P14 + P16. **Depends on:** P09, P07, P10.

## Suggestions and patch workflow
- Add a P02 job that requests suggestions for BREAKS/NEEDS_REVIEW and low-confidence semantic candidates using P09 prompts/providers. Bound concurrency and persist outcomes, source/confidence/reason, patch, status, discard reason, token/latency/cost metadata.
- Add job-based suggestion creation + SSE, list, accept, reject and edit APIs. Validate edited and generated patches server-side. Accept applies through the existing working-copy edit path with optimistic concurrency; conflicts return 409. Re-analyze after acceptance.
- UI shows rationale/evidence/confidence/source, Monaco diff, accept/reject/edit, discarded reasons and stale status. Bulk accept only high-confidence graph-derived suggestions. Show provider/privacy notice and require acknowledgement before first remote call.
- Make acceptance idempotent. A stale patch must not apply if the source file changed.

## Generated tests
- For changed symbols without affected-test coverage, request pytest tests using symbol code/signature/docstring, caller evidence and repository test style.
- Validate schema, parse/collect, pass on current code, kill at least one relevant mutation, contain real assertions, pass three deterministic runs, obey sandbox restrictions and perform no network/out-of-tmp writes. Store as test suggestions; acceptance adds the file and triggers re-analysis.
- Track acceptance/mutation-kill rates and token/latency/cost.

## Tests / acceptance
Mock provider cases: valid, out-of-list, non-applying, syntax-error, vacuous, failing, flaky and network-using output. Test accept/reject/edit, concurrency conflict, idempotency, stale suggestions, SSE ordering and re-analysis. End-to-end fixture must show BREAKS decreasing after a valid caller fix and a test gap closing after accepted generated test. Live model smoke test only if configured; report honestly.
