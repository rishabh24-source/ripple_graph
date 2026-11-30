# P13 - LLM layer

**Depends on:** P12. **Goal:** safe, structured, budgeted LLM access with real providers.

## Requirements
1. `app/llm/`: `Provider` protocol (`complete(messages, schema, params) -> ProviderResult` with
   usage and latency) with adapters for Anthropic, OpenAI and Ollama (HTTP), chosen by config
   (`LLM_PROVIDER`, `LLM_MODEL`, base URLs, timeouts; model names are config, never hard-coded
   defaults beyond documented examples). Use native structured output / tool-calling where the
   provider supports it, JSON-mode + validation otherwise. A `NoKeyProvider` fallback marks the
   feature disabled and returns deterministic-only results.
2. Prompt templates versioned in `app/llm/prompts/*.md` (Jinja-style, versioned ids) with golden
   tests. The prompt for a suggestion contains ONLY: the change (old/new code), target symbol
   code, call-site evidence, breakage reason (and for semantic candidates, the candidate code with
   a low-confidence label). All repository text is delimited and the system prompt states it is
   untrusted data (prompt-injection hardening); tool/function calling is NOT available to the model.
3. Output schema (pydantic): `{file, symbol, needs_change, why, confidence (0-1), patch (unified
   diff)}`. Reject anything referencing files/symbols outside the candidate list.
4. Safety pipeline before sending to a remote provider: secret redaction (key patterns for AWS,
   GCP, GitHub, Slack, Stripe, JWT, private keys, `password=`/`token=` assignments, high-entropy
   strings) with a redaction report (counts only); `.env`-like files never sent; per-project switch
   to forbid remote providers; local-only mode forces Ollama.
5. Reliability: retries with exponential backoff + jitter on 429/5xx, request timeouts, circuit
   breaker, concurrency limit, token budget per analysis and per user/day with accurate token
   counting (provider usage as the source of truth), cost estimate table configurable, content-hash
   cache (prompt+model+params -> response) on disk/DB with TTL, deterministic params
   (temperature 0 by default).
6. Patch validation module `app/llm/patch_validator.py` (used in P14): parse the diff, require the
   target file in the candidate list, `git apply --check` against a temp copy via `run_git`, apply,
   `ast.parse` every touched Python file, reject patches touching other files, binary files, or
   exceeding a line budget; return structured failure reasons.
7. Health/diagnostics endpoint `GET /llm/status` (provider, model, reachable, budget left).

## Tests (no network in CI)
Recorded-response fixtures for each provider adapter (request construction + response parsing),
mock-server tests for retry/backoff/circuit breaker, redaction corpus (positive and negative
cases, no false redaction of normal identifiers), prompt golden tests, injection test (malicious
comment in code cannot cause out-of-list output), cache hit = zero provider calls, budget
enforcement, no-key fallback, patch validator cases (clean, conflicting, syntax error, other file).
An opt-in live smoke test (`RUN_LIVE_LLM=1`) for each configured provider writes
`docs/LLM_SMOKE.md` with real timings/tokens.

## Acceptance
Full suites green; if keys/Ollama are available, run the live smoke tests and report results,
otherwise state clearly that they were not run.
