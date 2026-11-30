# P07 — Risk scoring, decision gate, analysis API and impact UI
**Sources:** original P09 + P10. **Depends on:** P02, P04, P06.

## Analysis engine and API
- Implement deterministic risk scoring over impacted nodes using graph path confidence, severity, hop decay, fan-in exposure and affected-test coverage gap. Use noisy-OR for multiple causes; configurable weights/gamma from `risk_weights.json`. Return each score's complete term breakdown and minimal affecting changes.
- Implement configurable GO / REVIEW / NO_GO policy. Unresolved BREAKS or score above threshold => NO_GO; NEEDS_REVIEW or changed-symbol test gap => REVIEW; otherwise GO. Include parse errors, unresolved-call ratio and dynamic-site caveats. State clearly that the gate is advisory, not a guarantee.
- Provide a typed deterministic `AnalysisResult` and pipeline combining changes, impacts, breakages, affected tests, risk, gate and timings. Cache by baseline/working fingerprints and config/weights hashes.
- `POST /projects/{id}/analyze` runs as a P02 job and returns 202/job metadata; provide analysis list/detail and Markdown report endpoints. Re-index stale revisions inside the job.
- Generate Markdown reports as a pure function with golden-file tests.

## UI
- Add Analyze Changes action, job progress and result page; retain old diff page as deprecated.
- Show gate/reasons/caveats, changed symbols, severity-coloured impact graph with evidence tooltips, ranked/virtualized impact table, affected tests with copyable pytest command, and detail drawer with score breakdown.
- Clicking an item opens Monaco at the correct file/line with BREAKS gutter marker and deep link. Export Markdown and JSON.
- Refactor oversized DependencyGraph components safely; use labels/icons as well as colour and meet WCAG AA.

## Tests / acceptance
Test score range, monotonicity, formula breakdown, noisy-OR, gate truth table, unchanged-project GO, deterministic cache, golden report and end-to-end job. Playwright: edit signature → analyze → NO_GO → click BREAKS → correct editor line → export matching report. Test graph interaction at 5,000 nodes and record measured performance. Full backend/frontend tests, lint and e2e pass.
