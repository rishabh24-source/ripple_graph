"""Regression coverage for the pure P05 core."""

from app.engine.changes import extract_changes, minimal_affecting_changes
from app.engine.graph import add_edge, graph_summary, reverse_impact
from app.engine.indexer import index_sources
from app.engine.mapping import map_diff_lines
from app.engine.models import AnalysisConfig


def test_index_is_incremental_and_records_syntax_errors() -> None:
    first = index_sources({"a.py": "def f(a: int = 1, /, *x, b: str, **z) -> None:\n    return None\n"})
    second = index_sources({"a.py": "def f(a: int = 1, /, *x, b: str, **z) -> None:\n    return None\n", "bad.py": "def ("}, first)
    assert second.files[0] is first.files[0]
    assert second.files[0].symbols[0].parameters[0].kind == "positional_only"
    assert second.files[1].parse_error


def test_change_classes_and_ambiguous_rename() -> None:
    before = index_sources({"a.py": "def f(x=1):\n    \"doc\"\n    return x\n"})
    after = index_sources({"a.py": "def g(x=1):\n    \"doc\"\n    return x\n"})
    kinds = {item.kind for item in extract_changes(before, after)}
    assert "renamed" in kinds
    assert minimal_affecting_changes(extract_changes(before, after))


def test_structural_change_classes_and_parameter_details() -> None:
    before = index_sources({"a.py": "class Base: pass\nclass C(Base):\n    \"one\"\n    def f(self, a: int = 1):\n        return a\n"})
    after = index_sources({"a.py": "class Other: pass\nclass C(Other):\n    \"two\"\n    def f(self, /, a: str = 2):\n        return a + '!'\n"})
    changes = extract_changes(before, after)
    kinds = {change.kind for change in changes}
    assert {"signature_changed", "body_changed", "bases_changed", "renamed"} <= kinds
    signature = next(change for change in changes if change.kind == "signature_changed")
    assert signature.details["before"] != signature.details["after"]


def test_deleted_lines_use_baseline_coordinates_not_working_heuristics() -> None:
    baseline = index_sources({"a.py": "def removed():\n    return 1\n\nvalue = 1\n"})
    working = index_sources({"a.py": "value = 1\n"})
    mapping = map_diff_lines({"files": [{"path": "a.py", "added_lines": [], "deleted_lines": [2, 4]}]}, baseline, working)
    assert mapping["mapped"][0]["symbol"]["name"] == "removed"
    assert mapping["module_level"] == [{"path": "a.py", "line": 4, "change_type": "deleted", "revision": "baseline"}]


def test_reverse_impact_keeps_equal_shortest_paths_and_cycles() -> None:
    import networkx as nx
    graph = nx.DiGraph()
    add_edge(graph, "a", "target", "CALLS", evidence=[{"line": 1}])
    add_edge(graph, "b", "target", "CALLS")
    add_edge(graph, "root", "a", "CALLS")
    add_edge(graph, "root", "b", "CALLS")
    add_edge(graph, "target", "root", "CALLS")
    result = reverse_impact(graph, "target", AnalysisConfig(max_depth=2))
    assert next(item for item in result if item["node_id"] == "root")["distance"] == 2
    assert graph_summary(graph)["edge_counts"]["CALLS"] == 5


def test_engine_has_no_application_layer_imports() -> None:
    from pathlib import Path
    root = Path(__file__).parents[1] / "app" / "engine"
    forbidden = ("fastapi", "sqlalchemy", "app.config")
    assert not [path for path in root.glob("*.py") if any(word in path.read_text(encoding="utf-8") for word in forbidden)]
