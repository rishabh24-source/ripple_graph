# P09 — Local code retrieval and safe LLM provider layer
**Sources:** original P12 + P13. **Depends on:** P05.

## Retrieval
- Implement symbol-based chunks using stored line ranges; also chunk README/docstrings/config with size limits. Stable IDs derive from file, qualified name and content hash.
- Add configurable sentence-transformers embeddings (CPU default, lazy load, batch/device/cache/offline options) with content-hash caching.
- Provide a vector-store interface with persistent Chroma default and FAISS alternative; isolate collections by project/revision/model; incrementally embed only changed chunks and remove deleted chunks.
- Retrieve candidates as graph impacts UNION top-k semantic neighbors of both old/new changed code. Label graph/semantic/both with scores, ranks and rationale. Fuse dense and BM25 using reciprocal-rank fusion; optional reranker. Expose inspection API and retrieval evaluation script. Keep LangChain/LlamaIndex adapters optional.

## LLM layer
- Define a provider protocol and real OpenAI, Anthropic and Ollama adapters. Configuration selects provider/model/base URL/timeouts. No-key fallback must preserve deterministic-only functionality.
- Use versioned prompt templates and strict Pydantic output schema. Prompt contains only change, target code, call-site evidence and allowed candidate code. Treat repository text as untrusted; reject any output outside the candidate list.
- Before remote calls redact common cloud/API/JWT/private-key/password/token/high-entropy secrets; never send `.env` files. Support project remote-provider opt-out and local-only mode.
- Add timeout/retry/backoff, circuit breaker, concurrency and per-analysis/user budgets, provider usage accounting, configurable cost estimates, deterministic defaults and content-hash response cache.
- Validate patches against a temporary copy: allowed target only, clean `git apply --check`, apply, AST-parse touched Python files, enforce line limits, return structured failure reasons.
- Add `/llm/status`; never expose secrets or source code in logs.

## Tests / acceptance
No network in CI: recorded adapter fixtures, retry/circuit tests, redaction corpus, prompt golden/injection tests, cache/budget/no-key tests and patch validation cases. Test incremental embeddings, deletion, collection isolation, fusion ranks and candidate source labels. Provide offline fake-embedder tests; mark real model tests slow. Optional live provider smoke test writes `docs/LLM_SMOKE.md`; if unavailable, state not run. Record retrieval latency; no invented benchmark results.
