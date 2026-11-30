# P12 — Co-change evaluation, risk calibration and model comparison
**Source:** original P17. **Depends on:** P08, P11.

Build a reproducible second evaluation track. No fabricated results and no hand-edited paper numbers.

## Requirements
- Define co-change ground truth from commits where additional non-test files were edited with the primary change hidden. Evaluate file/symbol precision, recall, F1, hit@k and MRR with bootstrap confidence intervals.
- Compare graph-only, semantic-only, graph+semantic, graph+semantic+LLM, historical co-change baseline (no future leakage) and random-k. For LLM variants record patch-apply, tests-pass, BREAKS-fixed, tokens, latency and cost.
- Run model bake-off on at least two locally available Ollama code models and one hosted model if credentials/access exist. Record exact model tags/digests, quality/cost/latency and failure taxonomy. Clearly mark unavailable providers as skipped.
- Calibrate risk weights on labelled data with repository-level train/test split. Report PR-AUC, calibration curve and Brier score against defaults. Change `risk_weights.json` only if held-out results improve.
- Evaluate NO_GO against actual test failures; include confusion matrix and safety miss rate. Compare navigation with Sourcegraph only if an instance is available; otherwise record skip reason.
- Use at least three seeds for stochastic runs. Generate raw CSVs, plots and Markdown/LaTeX tables by scripts. Every paper value must link to a result file.

## Tests / acceptance
Test co-change metrics, no-history-leakage, repository split, calibration on synthetic known-answer data and table generation. `make eval-smoke` passes. Run full experiments where feasible and commit reproducible artifacts; list every skipped run and reason. Update `main.tex` only to include generated outputs; remove or relabel single-fixture claims as smoke tests.
