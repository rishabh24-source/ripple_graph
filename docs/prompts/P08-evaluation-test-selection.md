# P08 — Reproducible evaluation of affected-test selection
**Source:** original P11. **Depends on:** P07.

Build an evaluation harness that imports only the pure `app.engine` layer.

## Requirements
- Pin at least 8 deterministic open-source Python repositories by URL and commit SHA; document selection criteria and per-repo setup. Actually prepare/run them; log exclusions and failures in `skipped.csv`.
- Deterministically sample eligible commits (non-test Python changes, bounded changed-file count), stratified across signature/deletion/rename/body/module changes. Target 30 commits/repo where available.
- Build ground truth from coverage.py dynamic test contexts and AST mutation testing of changed functions. Include arithmetic/comparison/boolean/return/call/default/signature mutants; cap and seed sampling. Run tests twice to detect flakiness and log exclusions.
- Compare RippleGraph configurations (depth and relevant graph/config switches) against run-all, changed-test-files, import-closure, prior CALLS-only, dynamic-coverage oracle and budget-matched random-k baselines through one Selector interface.
- Report precision, recall, F1, suite reduction, selected count, time, missed-failing-test rate and unresolved-call ratio per commit and aggregate. Include macro/micro metrics, 95% bootstrap CIs, paired Wilcoxon tests/effect sizes; undefined precision remains undefined.
- Make runs seeded, resumable/cached, parallel, time-limited and isolated. Record versions, machine details and seeds. Generate raw CSV, Markdown/LaTeX tables and plots from scripts only.

## Tests / acceptance
Unit-test metrics (including empty selection), bootstrap determinism, mutators, sampler and Selector contract. `make eval-smoke` must finish under five minutes on committed fixtures and produce all expected outputs; run `make eval-full` where feasible. Never invent results: commit code/config, provide result directory and summary, and log every unrun repo/experiment with a reason.
