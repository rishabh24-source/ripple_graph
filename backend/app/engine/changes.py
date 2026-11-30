"""Deterministic structural revision comparison."""

from __future__ import annotations

from difflib import SequenceMatcher

from .models import AtomicChange, RevisionIndex, Symbol


def _symbols(index: RevisionIndex) -> list[Symbol]: return [symbol for file in index.files for symbol in file.symbols]

def _signature(symbol: Symbol) -> tuple[object, ...]:
    return (tuple((x.name, x.kind, x.annotation, x.default) for x in symbol.parameters), symbol.return_annotation, tuple(symbol.decorators))

def _similarity(a: Symbol, b: Symbol) -> float:
    return SequenceMatcher(None, a.body_hash, b.body_hash).ratio()

def extract_changes(before: RevisionIndex, after: RevisionIndex, config=None) -> list[AtomicChange]:
    """Compare symbols and use only unique best body matches for moves/renames."""
    from .models import AnalysisConfig
    config = config or AnalysisConfig()
    old, new = {x.qualified_name: x for x in _symbols(before)}, {x.qualified_name: x for x in _symbols(after)}
    result: list[AtomicChange] = []
    for name in sorted(old.keys() & new.keys()):
        a, b = old[name], new[name]
        if a.full_hash == b.full_hash:
            continue
        if _signature(a) != _signature(b):
            result.append(AtomicChange(kind="signature_changed", before=a, after=b, details={"before": _signature(a), "after": _signature(b)}))
        if a.bases != b.bases:
            result.append(AtomicChange(kind="bases_changed", before=a, after=b))
        if a.body_hash != b.body_hash:
            result.append(AtomicChange(kind="body_changed", before=a, after=b))
        elif a.docstring != b.docstring:
            result.append(AtomicChange(kind="docstring_only", before=a, after=b))
        elif config.include_cosmetic_changes:
            result.append(AtomicChange(kind="cosmetic", before=a, after=b))
    unmatched_old, unmatched_new = [old[k] for k in sorted(old.keys() - new.keys())], [new[k] for k in sorted(new.keys() - old.keys())]
    pairs: list[tuple[Symbol, Symbol]] = []
    if config.detect_renames:
        for candidate in unmatched_old:
            matches = [x for x in unmatched_new if _similarity(candidate, x) >= config.rename_similarity_threshold]
            unique = sum(_similarity(other, matches[0]) >= config.rename_similarity_threshold for other in unmatched_old)
            if len(matches) == 1 and unique == 1:
                pairs.append((candidate, matches[0]))
    paired_old, paired_new = {id(a) for a, _ in pairs}, {id(b) for _, b in pairs}
    for a, b in pairs:
        result.append(AtomicChange(kind="moved" if a.name == b.name else "renamed", before=a, after=b))
    result.extend(AtomicChange(kind="deleted", before=x) for x in unmatched_old if id(x) not in paired_old)
    result.extend(AtomicChange(kind="added", after=x) for x in unmatched_new if id(x) not in paired_new)
    return sorted(result, key=lambda x: (x.kind, (x.after or x.before).qualified_name))

def minimal_affecting_changes(changes: list[AtomicChange]) -> list[AtomicChange]:
    """Drop cosmetic records when a structural change already covers the same symbol."""
    structural = {(x.after or x.before).qualified_name for x in changes if x.kind != "cosmetic"}
    return [x for x in changes if x.kind != "cosmetic" or (x.after or x.before).qualified_name not in structural]
