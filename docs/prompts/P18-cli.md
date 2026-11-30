# P18 - CLI (`ripplegraph`)

**Depends on:** P09. **Goal:** developers and CI use the engine without the server.

## Requirements
1. Console entry point `ripplegraph` and `python -m ripplegraph` (packaging via `pyproject.toml`
   for the backend package; extras: `[llm]`, `[retrieval]`). Library mode calls `app.engine`
   directly (no DB, no FastAPI).
2. `ripplegraph analyze --repo . --base REF --head REF [--format markdown|json|sarif]
   [--config ripplegraph.toml] [--depth N] [--select-tests] [--fail-on review|no-go]
   [--llm --provider X --model Y] [--output FILE]`. Computes base/head via git worktrees/archives
   (never touching the user's working tree), supports `--head WORKTREE` for uncommitted changes.
3. Exit codes: 0 GO, 1 REVIEW with `--fail-on review`, 2 NO_GO, 3 usage/internal error.
4. `ripplegraph tests --repo . --base REF --head REF` prints the affected pytest ids (one per line)
   safe to pipe to `pytest`; `ripplegraph explain <symbol>`; `ripplegraph server` remote mode
   (analyse via API token, P21) behind `--server URL`.
5. Config file `ripplegraph.toml` (analysis config, gate policy, ignore globs, LLM settings).
   Environment variable overrides; secrets only from env.
6. Reuse `reporting/report_generator.py` for Markdown; add SARIF output (rules for BREAKS,
   NEEDS_REVIEW) for code-scanning upload.
7. Helpful errors, `--verbose`, progress to stderr, stdout reserved for results, shell completion.

## Tests
Temp git repos covering each change type; exit codes; JSON validates against the pydantic schema;
SARIF validates against the SARIF 2.1.0 schema (vendored); `--head WORKTREE`; user's tree
unchanged; `--llm` with no key degrades with a warning; clean-venv install test
(`pip install .` then `ripplegraph --help`); piping `tests` into pytest works.

## Acceptance
Full suites green; documented usage in `docs/CLI.md`.
