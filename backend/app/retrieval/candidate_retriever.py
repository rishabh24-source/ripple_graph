"""Semantic candidate retriever for uncovering non-static / hidden dependencies."""

from __future__ import annotations

from app.retrieval.embedding_engine import symbol_to_document
from app.retrieval.vector_index import SymbolVectorIndex


def retrieve_hidden_candidates(
    index_data: dict,
    changed_symbols: list[dict],
    static_impact_ids: set[str],
    diff_text: str = "",
    top_k: int = 5,
) -> list[dict]:
    """
    Find symbols semantically related to the changed symbols/diff that were NOT
    already discovered by the static call-graph BFS.
    """
    symbols = index_data.get("symbols", [])
    if not symbols or not changed_symbols:
        return []

    exclude = {s.get("symbol_id", "") for s in changed_symbols} | static_impact_ids
    query_parts = [symbol_to_document(sym) for sym in changed_symbols]
    if diff_text:
        query_parts.append(diff_text[:1500])
    query_text = " ".join(query_parts)

    vector_index = SymbolVectorIndex(symbols)
    return vector_index.search(
        query_text=query_text,
        exclude_symbol_ids=exclude,
        top_k=top_k,
        min_score=0.18,
    )
