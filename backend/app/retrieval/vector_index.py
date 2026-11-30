"""In-memory vector index for semantic similarity search over repository symbols."""

from __future__ import annotations

from dataclasses import dataclass

from app.retrieval.embedding_engine import (
    compute_tf_vector,
    cosine_similarity,
    symbol_to_document,
)


@dataclass(frozen=True)
class IndexedVector:
    symbol: dict
    vector: dict[str, float]


class SymbolVectorIndex:
    """Deterministic cosine-similarity index over AST-extracted symbols."""

    def __init__(self, symbols: list[dict]) -> None:
        self._entries: list[IndexedVector] = []
        for sym in symbols:
            doc = symbol_to_document(sym)
            vec = compute_tf_vector(doc)
            if vec:
                self._entries.append(IndexedVector(symbol=sym, vector=vec))

    def search(
        self,
        query_text: str,
        exclude_symbol_ids: set[str] | None = None,
        top_k: int = 5,
        min_score: float = 0.15,
    ) -> list[dict]:
        """Return top-K symbols sorted deterministically by descending similarity."""
        query_vec = compute_tf_vector(query_text)
        if not query_vec:
            return []

        excluded = exclude_symbol_ids or set()
        scored: list[tuple[float, str, dict]] = []

        for entry in self._entries:
            sym_id = entry.symbol.get("symbol_id", "")
            if sym_id in excluded:
                continue
            score = cosine_similarity(query_vec, entry.vector)
            if score >= min_score:
                scored.append((round(score, 4), entry.symbol.get("qualified_name") or "", entry.symbol))

        scored.sort(key=lambda item: (-item[0], item[1]))
        return [
            {
                "symbol_id": sym.get("symbol_id"),
                "name": sym.get("name"),
                "qualified_name": sym.get("qualified_name"),
                "file": sym.get("file"),
                "start_line": sym.get("start_line"),
                "end_line": sym.get("end_line"),
                "similarity": score,
            }
            for score, _, sym in scored[:top_k]
        ]
