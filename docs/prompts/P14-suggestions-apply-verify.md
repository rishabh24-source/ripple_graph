# P14 - Suggestions API and apply/verify UI

**Depends on:** P13, P10. **Goal:** from analysis to reviewed, applied, re-verified fixes.

## Requirements
1. Orchestrator `app/services/suggestions.py` (job): for each BREAKS/NEEDS_REVIEW item and each
   semantic candidate (low-confidence label), build the P13 prompt, call the provider (bounded
   concurrency), validate (schema, candidate-list, patch validator), store each outcome
   (accepted-for-review or discarded WITH reason) in `suggestions` (extend table: analysis_id,
   file, symbol, source, confidence, why, patch, status
   `proposed|accepted|rejected|edited|discarded`, discard_reason, tokens, latency, cost).
2. API: `POST /projects/{id}/suggestions` (job; SSE stream of results), `GET .../suggestions`,
   `POST /suggestions/{id}/accept|reject`, `PUT /suggestions/{id}` (edited patch, re-validated).
   Accept applies the patch to the working copy through the same code path as `PUT /file`
   (optimistic concurrency; conflict -> 409 with guidance), then enqueues a re-analysis.
3. UI: suggestion cards (why, confidence, source badge, call-site evidence), Monaco diff of the
   proposed patch, Accept / Reject / Edit (editable diff re-validated server-side), bulk
   accept for high-confidence graph suggestions only, discarded suggestions viewable with
   reasons. After Accept: automatic re-analysis and an animated BREAKS counter going down with the
   history of counts (sparkline). Privacy notice with provider name shown before the first LLM call;
   user must acknowledge.
4. Idempotent: accepting twice does nothing; stale suggestions (file changed) are marked stale.

## Tests
Mocked provider: valid kept; non-applying/syntax-error/out-of-list discarded with reason;
accept applies exactly the patch and bumps fingerprint; conflict path; re-analysis reduces BREAKS
on a fixture where the suggestion is a correct caller fix (end-to-end through the real engine and
a scripted provider); SSE order; Playwright flow upload -> edit signature -> analyze -> suggest ->
accept -> BREAKS goes to zero.

## Acceptance
Full suites and e2e green. In the report include the BREAKS counts before/after for the e2e run.
