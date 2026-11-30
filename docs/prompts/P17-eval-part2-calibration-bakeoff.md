# P17 - Evaluation part 2: "where else to change", calibration, model bake-off

**Depends on:** P11, P14, P16. No time limit: completeness and validity first.

## Requirements
1. Part 2 task: commits whose history shows the author edited OTHER non-test files in the same
   commit. Hide those edits; given only the primary change, each method proposes files/symbols to
   co-change. Ground truth: the files/symbols actually co-changed (Zimmermann-style co-change). Metrics:
   precision, recall, F1 at file and symbol level, hit@k, MRR, with bootstrap CIs.
2. Variants (ablation): graph-only; semantic-only; graph+semantic; graph+semantic+LLM; each
   LLM variant across providers/models. Also a co-change-history baseline (association rules
   mined from earlier commits only, no leakage) and random-k. Record for LLM variants:
   patch-applies rate, tests-pass rate (affected tests via the sandbox runner), BREAKS-fixed rate,
   tokens, latency, cost.
3. Model bake-off: same prompts across (a) at least two local Ollama code models (e.g. Code Llama,
   StarCoder2, DeepSeek-Coder families; choose the installed tags and record exact tags/digests) and
   (b) at least one hosted model. Report quality vs cost vs latency; include failure taxonomy
   (invalid JSON, out-of-list, non-applying patch, syntax error, wrong fix).
4. Risk calibration: build a labelled dataset (impacted node -> broke under mutant/real commit?)
   from P11 ground truth B; split BY REPOSITORY (assert no overlap); fit weights (logistic
   regression with regularisation), report PR-AUC, calibration curve, Brier score on held-out
   repos vs the default weights; write the fitted `risk_weights.json` only if it improves
   held-out performance; otherwise keep defaults and say so.
5. Gate evaluation: precision/recall of NO_GO against "tests actually failed", with confusion
   matrix and the safety miss rate.
6. Navigation comparison with Sourcegraph find-references on a sample of symbols if a Sourcegraph
   instance (OSS/Docker) is available; document setup; skip with a logged reason otherwise.
7. 3 seeds for every stochastic component (LLM sampling temperature > 0 variant, mutant sampling,
   sampling order). Raw CSVs + Markdown/LaTeX mean+std tables + plots by script (`make report-tables`).
8. Update `main.tex` ONLY by including generated table/figure files; delete the prior single-fixture
   claims from the results section or relabel them as a smoke test. Every number in the paper must
   trace to a CSV.

## Tests
Co-change metric unit tests on hand-built cases; leakage test (mined rules use only earlier
commits); repo-level split test; calibration metrics on synthetic data with known answers; table
generator snapshot tests.

## Acceptance
`make eval-smoke` passes; full runs executed and results committed as artifacts/CSVs (not
hand-edited); report lists every skipped item and why.
