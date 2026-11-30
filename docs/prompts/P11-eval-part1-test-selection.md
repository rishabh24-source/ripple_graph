# P11 - Evaluation harness, part 1: test selection

**Depends on:** P09. **Goal:** a rigorous, reproducible measurement of test-selection quality.
There is NO time limit: prefer completeness and statistical validity over speed.

## Requirements
1. `experiments/` package using only `app.engine` (engine purity). `experiments/repos.yaml`:
   pinned list of >= 8 open-source Python repos (URL + commit SHA) with pytest suites that run
   deterministically in < 10 min, chosen by documented criteria; per-repo environment recipe
   (venv/uv, requirements, env vars). Provide `experiments/prepare.py` to clone/install into
   `experiments/work/` (gitignored). Research and verify candidate repos by actually running them;
   record those excluded and why in `experiments/results/skipped.csv`.
2. Commit sampler: from history select commits touching >= 1 non-test Python file, <= 15 changed
   files, deterministic by seed; classify each commit by change types present (signature,
   deletion, rename, body-only, module-level) to ensure coverage of each type; target >= 30
   commits per repo where available.
3. Ground truth A: tests executing any changed function, via coverage.py dynamic contexts
   (`dynamic_context=test_function`) on the PARENT and the commit; changed functions = atomic
   changes (from the engine) mapped to coverage lines. Ground truth B: mutation-based. Implement
   an AST mutator (arithmetic, comparison, boolean, return-constant, remove-call, change-default,
   signature mutants: add/remove param, rename keyword) limited to changed functions; run the
   suite under each mutant; B = tests that fail under >= 1 mutant (killed). Cap mutants per
   function and sample with the seed. Flaky detection: run each test set twice; exclude flaky
   tests and log them.
4. Methods compared: RippleGraph for EVERY `AnalysisConfig` variant (ablation grid: depth 1-5,
   with/without deleted-line mapping, module-level, inherits, imports, typed receivers off/on,
   confidence thresholds); baselines: run-all, changed-test-files, file-level import closure
   (Ekstazi/STARTS-style static), CALLS-only old prototype, dynamic-coverage oracle, random-k
   (same budget as RippleGraph). All run through one `Selector` interface.
5. Metrics per commit and aggregated (macro and micro): recall (safety), precision, F1, suite
   reduction, selected count, selection time, miss rate (fraction of commits with any missed
   failing test), unresolved-call ratio. 95% bootstrap CIs; paired Wilcoxon signed-rank between
   RippleGraph variants and each baseline; effect sizes. Undefined precision (empty selection) is
   reported as undefined, never 0.
6. Seeds: run each configuration with 3 seeds (affects commit sampling order, mutant sampling,
   random baseline). Deterministic components should show zero variance; report it.
7. Engineering: resumable (cache per repo/commit/config), parallel workers, per-run timeouts,
   isolated execution (docker or tmp dirs; never mutate originals), manifest recording versions,
   seeds, machine info. Outputs: raw CSVs (`experiments/results/*.csv`), mean/std tables in
   Markdown and LaTeX, plots (PNG/PDF) produced only by scripts. `make eval-smoke` (fixtures,
   < 5 min) and `make eval-full`.

## Tests
Metric functions on hand-computed cases (empty/undefined), bootstrap determinism, mutator
(each operator produces valid, different code), sampler determinism, `Selector` conformance,
smoke run end-to-end on committed fixtures producing all CSVs, same seed -> identical bytes.

## Acceptance
`make eval-smoke` passes. Then RUN `make eval-full` and commit nothing but code/config; attach
the results directory path and the summary table to the report. If any repo could not run, it must
appear in skipped.csv with the reason.
