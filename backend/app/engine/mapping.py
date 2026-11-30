"""Version-aware diff line mapping without line-adjacency guesses."""

from __future__ import annotations

from .models import RevisionIndex, Symbol


def _enclosing(index: RevisionIndex, path: str, line: int) -> Symbol | None:
    candidates = [item for record in index.files if record.path == path for item in record.symbols if item.start_line <= line <= item.end_line]
    return min(candidates, key=lambda item: (item.end_line - item.start_line, item.qualified_name), default=None)


def map_diff_lines(diff: dict[str, object], baseline: RevisionIndex, working: RevisionIndex) -> dict[str, list[dict[str, object]]]:
    """Map old and new coordinates to their respective revision's smallest symbol."""
    mapped: list[dict[str, object]] = []
    module: list[dict[str, object]] = []
    for file_change in diff.get("files", []):  # type: ignore[union-attr]
        path = file_change["path"]
        for kind, index, key in (("added", working, "added_lines"), ("deleted", baseline, "deleted_lines")):
            for line in file_change.get(key, []):
                symbol = _enclosing(index, path, line)
                item = {"path": path, "line": line, "change_type": kind, "revision": "working" if kind == "added" else "baseline"}
                if symbol:
                    mapped.append({**item, "symbol": symbol.model_dump(mode="json")})
                else:
                    module.append(item)
    return {"mapped": sorted(mapped, key=lambda item: (item["path"], item["line"], item["change_type"])), "module_level": sorted(module, key=lambda item: (item["path"], item["line"], item["change_type"]))}
