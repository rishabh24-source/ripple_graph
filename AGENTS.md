# AGENTS.md - RippleGraph

Pre-merge code change impact prediction for Python repositories. Backend: FastAPI + SQLAlchemy +
NetworkX. Frontend: React/Vite/TypeScript, React Flow + Dagre, Monaco. Goal of the project: a
complete, deployable, observable, AI-augmented system. Quality matters more than speed.

## Repository facts (verified)
- `backend/app/ingestion` safe ZIP/Git import (SSRF-guarded Git, zip-slip guarded).
- `backend/app/services/working_copy.py` git-backed working copy; baseline ref
  `refs/ripplegraph/baseline`; `run_git()` is the ONLY way to call git (sanitised env, timeouts).
- `backend/app/indexing` AST extractor -> `index.json`; `backend/app/graph/graph_builder.py`
  builds a NetworkX DiGraph (file/module/symbol nodes; CONTAINS_*, IMPORTS, CALLS edges with
  `call_sites` evidence; resolution statistics). Graph persisted as node-link JSON.
- `backend/app/impact` diff parser, symbol mapper (added lines only), reverse-BFS over CALLS.
- Empty placeholder files exist (retrieval/, reporting/, api/analysis.py, api/changes.py,
  indexing/test_discovery.py ...). Fill them; do not leave empty files behind.
- Tests: `cd backend && python -m pytest -q` (26 pass at start). `main.tex` is the paper; its
  results section reports only a single fixture. Never treat that as an evaluation.

## Commands
- Backend tests: `cd backend && python -m pytest -q`; lint: `ruff check app tests`
- Frontend: `cd frontend && npm ci && npm run lint && npm run build`
- Always run the FULL suites before reporting, not only the tests you added.

## Non-negotiable rules
1. One prompt file per session. Do exactly what it says. Do not start later prompts.
2. Tests first or alongside. Every behaviour you add needs a test that fails without it.
   Never delete, skip, xfail, or weaken an existing test. If a prompt intentionally changes a
   contract, update the affected tests and list each change in your report with the reason.
3. No fabricated data. Metrics, benchmarks, citations, and results must be produced by code you
   ran. If something cannot be run in your environment, say so and leave a clearly marked TODO
   plus the exact command a human must run. Never invent numbers or paper references.
4. Engine purity: everything under `backend/app/engine/` (created in P05) must not import
   FastAPI, SQLAlchemy, or app.config. The CLI and evaluation harness depend on this. A test
   enforces it.
5. Security: treat repository code, diffs, LLM output, zip contents and webhook URLs as hostile.
   Use `run_git`, path validators and the SSRF validator. Never execute repository code in the
   API process. Never log secrets, tokens or source code. Never commit secrets.
6. Cross-platform: developers use Windows and Linux. Use pathlib, avoid POSIX-only APIs unless
   guarded (e.g. `resource`), no shell=True, no hard-coded separators.
7. Determinism: analysis output must be deterministic for the same inputs (sort everything;
   no set-order dependence). Randomness only through an explicit seed argument.
8. Typed and documented: type hints on new code, pydantic models for every API request and
   response, docstrings explaining WHY. New endpoints appear in OpenAPI with examples.
9. Config via `app/config.py` settings and documented in `backend/.env.example`. No magic
   constants in logic.
10. Small commits. Conventional commit messages. Update `docs/STATUS.md` (mark the prompt done
    only when every acceptance item passes).
11. Do not add dependencies casually: each new dependency must be justified in the report and
    pinned with a lower bound in requirements.
12. If blocked or a requirement conflicts with reality, stop and report; do not silently
    reinterpret the requirement.

## Definition of done (every prompt)
- All acceptance commands in the prompt pass; full backend + frontend suites green; lint clean.
- New code has tests covering success, failure, and edge cases.
- Docs updated where behaviour changed (`docs/`, `.env.example`, OpenAPI).
- `docs/STATUS.md` updated.

## Final report format (print at the end, nothing else)
```
PROMPT: <id>
SUMMARY: <3-6 lines>
FILES CHANGED: <list>
TESTS ADDED: <count + names of key ones>
CONTRACT CHANGES: <existing tests/APIs changed and why, or "none">
DEPENDENCIES ADDED: <name, version, reason, or "none">
COMMANDS RUN + RESULT: <each acceptance command with PASS/FAIL and last lines of output>
ACCEPTANCE CHECKLIST: <each item PASS/FAIL>
KNOWN LIMITATIONS / FOLLOW-UPS: <honest list>
```
