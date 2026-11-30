# RippleGraph Codex prompt pack

30 sequential prompts (P00-P29) that take RippleGraph from prototype to a complete, tested,
containerised, Kubernetes-deployable, observable product.

## Setup
1. Copy `AGENTS.md` to the repository root (Codex reads it automatically).
2. Copy `prompts/` to `docs/prompts/` and `scripts/run_prompt.sh` to `scripts/`.
3. Commit. Work on a branch per prompt.

## Workflow (per prompt)
1. `scripts/run_prompt.sh P03` (creates branch, runs Codex with the prompt, then runs the gate).
   Or paste the prompt file into Codex manually.
2. Read the final report. Re-run the acceptance commands yourself; do not trust the report alone.
3. If anything fails, send Codex the failure output and ask it to fix within the same prompt.
4. Merge only when the gate is green. Then move on. Never skip ahead.

Verify the `codex` CLI flags on your installed version (`codex --help`); the helper script
assumes `codex exec "<prompt>"` runs non-interactively.

## Order and dependencies
See `RUN_ORDER.md`. Evaluation (P11) is deliberately early so every later feature is measured.
No evaluation deadline is assumed: prompts ask for complete, reproducible runs.
