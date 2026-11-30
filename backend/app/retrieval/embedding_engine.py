"""Lightweight deterministic token embedding engine for Python symbols."""

from __future__ import annotations

import math
import re
from collections import Counter

_SPLIT_RE = re.compile(r"[^a-zA-Z0-9]+")
_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")
_STOPWORDS = frozenset({"py", "def", "self", "cls", "return", "none", "true", "false", "the", "and", "for", "with"})


def tokenize_symbol_text(text: str) -> list[str]:
    """Split identifiers (snake_case and camelCase) and prose into lowercase tokens."""
    if not text:
        return []
    expanded = _CAMEL_RE.sub(r"\1 \2", text)
    raw_tokens = _SPLIT_RE.split(expanded.lower())
    return [tok for tok in raw_tokens if len(tok) >= 2 and tok not in _STOPWORDS]


def symbol_to_document(symbol: dict) -> str:
    """Build a searchable text representation of an indexed Python symbol."""
    parts = [
        symbol.get("name") or "",
        symbol.get("qualified_name") or "",
        symbol.get("file") or "",
        symbol.get("parameters") or "",
        symbol.get("docstring") or "",
    ]
    return " ".join(parts)


def compute_tf_vector(text: str) -> dict[str, float]:
    """Compute an L2-normalized term-frequency vector."""
    tokens = tokenize_symbol_text(text)
    if not tokens:
        return {}
    counts = Counter(tokens)
    norm = math.sqrt(sum(c * c for c in counts.values()))
    if norm == 0:
        return {}
    return {tok: count / norm for tok, count in counts.items()}


def cosine_similarity(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    """Compute cosine similarity between two sparse L2-normalized vectors."""
    if not vec_a or not vec_b:
        return 0.0
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    return sum(val * vec_b[k] for k, val in vec_a.items() if k in vec_b)
