# P12 - Retrieval (RAG foundation)

**Depends on:** P05. **Goal:** semantic neighbours of changed code, per project and revision,
fully local (no API key required).

## Requirements
1. `app/retrieval/` (fills placeholders): `chunker.py`, `embedding_engine.py`, `vector_index.py`,
   `candidate_retriever.py`. Chunk by symbol using stored line ranges; separate chunks for module
   docstrings, README, and config files (toml/yaml/ini/json) with size limits and overlap rules for
   long symbols. Chunk text = qualified name + signature + docstring + body. Stable chunk ids =
   (file, qualified name, content hash).
2. Embeddings: sentence-transformers with configurable model (`EMBEDDING_MODEL`; default a small
   general model, document code-specific alternatives), CPU by default, batch size, device,
   normalisation, model cache dir, lazy loading, offline mode after first download. Cache
   embeddings by content hash so unchanged chunks are never re-embedded.
3. Vector store behind an interface: Chroma persistent client (default) and FAISS implementation,
   one collection per (project, revision, model). Re-index embeds ONLY changed chunks and deletes
   removed ones (assert with a spy). Collections cleaned up on project delete.
4. Hybrid retrieval: dense + BM25 (`rank_bm25`) fused with reciprocal rank fusion; optional
   cross-encoder rerank behind a flag. Document the choice and evaluate it (below).
5. `candidate_retriever.py`: candidates = graph-impacted symbols UNION top-k semantic
   neighbours of each changed symbol's NEW and OLD code (excluding the changed symbol itself);
   each tagged `source = graph | semantic | both` with score(s), rank, and why. Deterministic
   ordering. `k`, similarity floor, and per-source caps configurable.
6. `GET /projects/{id}/retrieval?symbol=&k=` for inspection; retrieval runs as a job on index.
7. Optional LangChain/LlamaIndex adapter (`retrieval/adapters.py`) exposing the same index as a
   Retriever so the course tooling can be demonstrated; keep it optional (extra dependency group).
8. Retrieval evaluation script `experiments/eval_retrieval.py`: recall@k/MRR of finding co-changed
   symbols from history for dense / BM25 / hybrid / rerank. Results to CSV; no invented numbers.

## Tests
Fixture repo (near-duplicate function must appear as `semantic`; a distant graph-impacted symbol
as `graph`; both -> `both`); incremental re-embed count; separate collections per model;
deletion handling; hybrid fusion unit test with known ranks; offline test using a tiny local model
fixture or a deterministic fake embedder behind the same interface (real-model test marked
`@pytest.mark.slow`).

## Acceptance
Full suites green (slow tests run once manually and the result is reported); retrieval latency
recorded in the response and report.
