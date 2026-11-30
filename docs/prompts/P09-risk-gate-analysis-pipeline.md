# P09 - Risk score, decision gate, analysis pipeline

**Depends on:** P07, P08, P02. **Goal:** one deterministic, explainable analysis endpoint.

## Requirements
1. `engine/risk.py`. For each impacted node v: path confidence from the graph (max product of
   edge confidences), combine multiple affecting changes with noisy-OR
   `p(v) = 1 - prod(1 - sev(d) * pathconf(d,v) * gamma^(h-1))`, severity lattice from P08
   (BREAKS=1.0, NEEDS_REVIEW=0.5, SAFE=0.1; configurable), exposure term from log fan-in
   normalised by graph max, test-gap term `1 - covered` where covered = reached by an affected
   test. Final score 0-100 = weighted combination; weights and gamma loaded from
   `risk_weights.json` (defaults documented, calibrated in P17). Return the full term breakdown
   and the minimal set of affecting atomic changes for every impacted item (Chianti).
2. `engine/gate.py`: `GatePolicy` (thresholds configurable per project). Decision `GO | REVIEW |
   NO_GO` with reasons: any unresolved BREAKS -> NO_GO; score >= threshold -> NO_GO; any
   NEEDS_REVIEW or test gap on changed symbols -> REVIEW; else GO. Also output coverage caveats:
   unresolved-call ratio, dynamic sites near changes, parse errors. The gate is advisory; state
   limits in the response.
3. `engine/pipeline.py`: `analyze(working_tree, baseline_ref/tree, config) -> AnalysisResult`
   (pydantic, `schema_version`) combining changes, impacts, breakages, affected tests, risk, gate,
   timings. Deterministic and cache-keyed by (baseline fingerprint, working fingerprint,
   config hash, risk-weights hash).
4. API: `POST /projects/{id}/analyze` (job; body = AnalysisConfig overrides + gate policy),
   `GET /projects/{id}/analyses`, `GET /analyses/{id}`, `GET /analyses/{id}/report.md`.
   Stored in the `analyses` table. Auto re-index stale revisions inside the job.
5. `reporting/report_generator.py`: Markdown report (summary + gate banner, changed symbols,
   ranked impacts with evidence, BREAKS list with call sites, affected tests, caveats). Pure
   function over `AnalysisResult`; golden-file tested.
6. `docs/RISK.md` documents every formula, default, and rationale with units.

## Tests
Score range [0,100]; monotone in severity, path confidence, test gap and inverse in hop distance;
breakdown sums to the score within 1e-9; noisy-OR with two changes > either alone and <= 1;
gate truth table (all branches); unchanged project -> GO and zero impacts; cache hit on second
call; deterministic output bytes across runs; golden Markdown; end-to-end job via API on a
fixture project; stale revision auto re-indexed.

## Acceptance
Full suites green; `POST /analyze` on the upload->edit-signature scenario returns NO_GO with the
BREAKS call sites and exact affected pytest ids.
