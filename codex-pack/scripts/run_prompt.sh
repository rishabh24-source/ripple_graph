#!/usr/bin/env bash
# Usage: scripts/run_prompt.sh P03
# Creates a branch, runs Codex non-interactively with the prompt, then runs the quality gate.
set -euo pipefail
id="${1:?usage: run_prompt.sh P03}"
file=$(ls docs/prompts/"${id}"-*.md 2>/dev/null | head -n1 || true)
[ -n "$file" ] || { echo "prompt $id not found in docs/prompts"; exit 2; }
git diff --quiet && git diff --cached --quiet || { echo "working tree not clean"; exit 2; }
git switch -c "feat/${id,,}" 2>/dev/null || git switch "feat/${id,,}"
codex exec "$(cat "$file")"   # verify flags with: codex --help
echo "== gate =="
(cd backend && python -m pytest -q && ruff check app tests)
if [ -d frontend ]; then (cd frontend && npm run lint && npm run build); fi
echo "Gate passed. Now re-run the acceptance commands listed in $file yourself."
