# P29 - Documentation, demo, report, final acceptance

**Depends on:** all. **Goal:** a finished, understandable, verifiable product.

## Requirements
1. `README.md`: what it does, who it is for, features, architecture diagram (Mermaid), quick start
   (Compose), run locally (dev), run on Kubernetes (kind commands), configuration table (every env
   var), security/privacy notes (what leaves the machine, Ollama local option), limitations
   (dynamic dispatch, unsoundness, LLM errors, unresolved-call ratio, Python-only), roadmap.
2. Docs: `ARCHITECTURE.md` (components, data flow, job lifecycle, trace of one analysis),
   `OPERATIONS.md` (runbook: backups, restores, upgrades, scaling, troubleshooting), `API.md`
   (exported OpenAPI + examples), `USER_GUIDE.md`, `ETHICS.md` (responsible AI: data leaving the
   machine, hallucinated patches, advisory-only gate, biases, human-in-the-loop), `LIMITATIONS.md`.
3. Seeded demo repo (`demo/shop/`: realistic small project with tests) and `scripts/demo.sh`:
   upload -> change a signature -> analyze (NO_GO) -> suggestions -> accept -> re-analyze (GO) ->
   run affected tests -> show notification. Works on Compose and on kind (`MODE=compose|kind`).
   Also record the demo as a script of expected outputs used in CI.
4. Paper/report: regenerate every table and figure of `main.tex` from `experiments/results` via
   `make report-tables`; ensure no number lacks a source file; add a "Threats to validity" and a
   "Reproducibility" section (commands, versions, seeds). Compile the PDF in CI.
5. `docs/ACCEPTANCE.md`: a table mapping EVERY requirement from the original brief (Kubernetes,
   autoscaling, telemetry, CLI/CI, notifications, test selection, decision gate, RAG, LLM
   suggestions, evaluation, security) to the exact command/test that proves it, with PASS/FAIL and
   the date. Run them all in a final verification pass and record real results.
6. Version 1.0.0: changelog, tag instructions, `STATUS.md` all done.

## Acceptance
A teammate can follow the README cold: Compose up, run the demo, deploy to kind, open Grafana,
trigger a notification - each step works. `docs/ACCEPTANCE.md` has no FAIL lines and no
unexplained gaps; any unrun item is listed honestly with the command to run it.
