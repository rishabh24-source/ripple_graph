
import math
import time
from pathlib import Path

from app.engine.changes import extract_changes
from app.engine.indexer import index_sources
from app.engine.mapping import map_diff_lines
from app.graph.graph_builder import build_dependency_graph
from app.graph.graph_service import load_graph
from app.impact.diff_parser import parse_unified_diff
from app.impact.impact_analyzer import analyze_symbol_impact
from app.impact.symbol_mapper import map_changed_lines_to_symbols
from app.indexing.indexing_service import build_index_for_directory, load_index
from app.ingestion.file_discovery import discover_files
from app.services.project_service import get_project, get_working_copy
from app.services.revision_engine import index_revision
from app.telemetry import inc_counter, observe_duration


def compute_risk_score(impacts: list[dict], graph) -> dict:
    """
    Compute a 0-100 risk score per impacted node and overall.

    rho(v) = 100 * (w_h * 1/h(v)
                    + w_f * log(1 + deg_in(v)) / log(1 + max_deg_in)
                    + w_t * (1 - is_tested(v)))

    Weights: w_h=0.4, w_f=0.3, w_t=0.3
    """
    if not impacts:
        return {"score": 0, "level": "none", "max_node_risk": 0}

    w_h, w_f, w_t = 0.4, 0.3, 0.3

    # Compute in-degrees for all impacted symbol nodes in the graph.
    test_node_ids: set[str] = set()
    for _, attrs in graph.nodes(data=True):
        name = attrs.get("name", "") or ""
        qualified = attrs.get("qualified_name", "") or ""
        if name.startswith("test_") or "test_" in qualified:
            test_node_ids.add(attrs.get("symbol_id", ""))

    affected_test_symbol_ids: set[str] = {
        imp["symbol_id"] for imp in impacts if imp.get("symbol_id") and imp.get("node_type") == "symbol"
        and (
            (imp.get("name") or "").startswith("test_")
            or "test_" in (imp.get("qualified_name") or "")
        )
    }

    # Max in-degree for normalisation.
    max_deg_in = 1
    for node_id, attrs in graph.nodes(data=True):
        if attrs.get("node_type") == "symbol":
            d = graph.in_degree(node_id)
            if d > max_deg_in:
                max_deg_in = d

    scored_impacts = []
    for imp in impacts:
        node_id = imp.get("node_id", "")
        h = imp.get("hop_distance", 1)
        deg_in = graph.in_degree(node_id) if node_id in graph else 0
        is_tested = 1 if affected_test_symbol_ids else 0  # any test covers it

        rho = 100 * (
            w_h * (1.0 / h)
            + w_f * (math.log(1 + deg_in) / math.log(1 + max_deg_in))
            + w_t * (1.0 - is_tested)
        )
        rho = round(min(100, max(0, rho)), 1)
        scored_impacts.append({**imp, "risk_score": rho})

    max_score = max(i["risk_score"] for i in scored_impacts) if scored_impacts else 0
    if max_score >= 70:
        level = "critical"
    elif max_score >= 45:
        level = "high"
    elif max_score >= 20:
        level = "medium"
    else:
        level = "low"

    return {"score": round(max_score, 1), "level": level, "max_node_risk": max_score, "impacts": scored_impacts}


_compute_risk_score = compute_risk_score


def analyze_diff_against_graph(
    project_id: str,
    diff_text: str,
    index_data: dict,
    graph,
    max_depth: int = 3,
    revision_mapping: dict | None = None,
    atomic_changes: list | None = None,
) -> dict:
    """Run diff parsing, symbol mapping, reverse impact BFS, and risk scoring against a graph."""
    if not diff_text or not diff_text.strip():
        raise ValueError("Git diff cannot be empty.")

    if max_depth < 1 or max_depth > 10:
        raise ValueError("max_depth must be between 1 and 10.")

    if not index_data.get("symbols"):
        raise ValueError("Project has no indexed symbols.")

    _t0 = time.perf_counter()

    # Parse the submitted Git diff.
    diff_result = parse_unified_diff(diff_text)

    if not diff_result["files"]:
        raise ValueError(
            "No changed files found. Please provide a valid unified Git diff."
        )

    # Map changed lines to symbols.
    mapping_result = map_changed_lines_to_symbols(
        diff_result,
        index_data,
    )
    changed_symbols = mapping_result["changed_symbols"]

    # Analyze each changed symbol.
    combined_impacts = {}

    for changed_symbol in changed_symbols:
        symbol_id = changed_symbol["symbol_id"]
        impact_result = analyze_symbol_impact(
            graph=graph,
            symbol_id=symbol_id,
            max_depth=max_depth,
        )

        for impact in impact_result["impacts"]:
            impacted_id = impact.get("symbol_id")
            if not impacted_id:
                continue

            if impacted_id not in combined_impacts:
                combined_impacts[impacted_id] = {
                    **impact,
                    "affected_by": [symbol_id],
                }
            else:
                existing = combined_impacts[impacted_id]
                if symbol_id not in existing["affected_by"]:
                    existing["affected_by"].append(symbol_id)
                if impact["hop_distance"] < existing["hop_distance"]:
                    existing["hop_distance"] = impact["hop_distance"]
                    existing["impact_type"] = impact["impact_type"]
                existing["evidence"].extend(impact.get("evidence", []))

    impacts = list(combined_impacts.values())
    for impact in impacts:
        unique_evidence = {
            (item.get("file"), item.get("line"), item.get("expression")): item
            for item in impact.get("evidence", [])
        }
        impact["evidence"] = list(unique_evidence.values())

    impacts.sort(
        key=lambda item: (
            item["hop_distance"],
            item.get("qualified_name") or "",
        )
    )

    risk_result = compute_risk_score(impacts, graph)
    if risk_result.get("impacts"):
        impacts = risk_result["impacts"]

    risk_level = risk_result["level"]
    merge_decision = "go" if risk_level in ("none", "low") else "review" if risk_level == "medium" else "no-go"
    inc_counter("ripplegraph_diff_analyses_total", {"risk_level": risk_level})
    inc_counter("ripplegraph_impacted_entities_total", value=float(len(impacts)))
    if risk_level in ("high", "critical"):
        inc_counter("ripplegraph_high_risk_analyses_total")
    observe_duration("ripplegraph_diff_analysis_duration_seconds", time.perf_counter() - _t0)
    affected_test_names = sorted({
        imp.get("name", "")
        for imp in impacts
        if (imp.get("name") or "").startswith("test_")
    })

    affected_files = sorted({
        impact["file"]
        for impact in impacts
        if impact.get("file")
    })

    changed_files = sorted({
        symbol["file"]
        for symbol in changed_symbols
    })

    direct_count = sum(1 for item in impacts if item["hop_distance"] == 1)
    transitive_count = sum(1 for item in impacts if item["hop_distance"] > 1)

    return {
        "project_id": project_id,
        "status": "completed",
        "change_summary": {
            "files_changed": diff_result["files_changed"],
            "added_lines": diff_result["summary"]["added_lines"],
            "deleted_lines": diff_result["summary"]["deleted_lines"],
            "changed_symbols": len(changed_symbols),
            "unmapped_changes": mapping_result["unmapped_change_count"],
        },
        "changed_files": changed_files,
        "changed_symbols": changed_symbols,
        "impact_summary": {
            "max_depth": max_depth,
            "affected_entities": len(impacts),
            "direct_dependencies": direct_count,
            "transitive_dependencies": transitive_count,
            "affected_files": len(affected_files),
        },
        "risk": {
            "score": risk_result["score"],
            "level": risk_level,
            "merge_decision": merge_decision,
            "affected_tests": affected_test_names,
        },
        "affected_files": affected_files,
        "impacts": impacts,
        "unmapped_changes": mapping_result["unmapped_changes"],
        "revision_mapping": revision_mapping or {"mapped": [], "module_level": []},
        "atomic_changes": atomic_changes or [],
    }


def analyze_directory_diff(
    repo_root: Path,
    diff_text: str,
    max_depth: int = 3,
    project_id: str = "cli",
) -> dict:
    """Analyze a unified diff directly against a local repository directory using app.engine."""
    repo_root = repo_root.resolve()
    index_data = build_index_for_directory(repo_root, project_id=project_id)
    graph = build_dependency_graph(index_data)

    inventory = discover_files(repo_root)
    sources: dict[str, str] = {}
    for file_info in inventory["python_files"]:
        rel_path = file_info["path"]
        full_path = (repo_root / rel_path).resolve()
        if full_path.is_relative_to(repo_root) and full_path.is_file():
            try:
                sources[rel_path] = full_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue

    engine_index = index_sources(sources)
    diff_result = parse_unified_diff(diff_text)
    revision_mapping = map_diff_lines(diff_result, engine_index, engine_index)

    return analyze_diff_against_graph(
        project_id=project_id,
        diff_text=diff_text,
        index_data=index_data,
        graph=graph,
        max_depth=max_depth,
        revision_mapping=revision_mapping,
        atomic_changes=[],
    )


def analyze_code_change(
    project_id: str,
    diff_text: str,
    max_depth: int = 3,
) -> dict:
    if not diff_text or not diff_text.strip():
        raise ValueError("Git diff cannot be empty.")

    if max_depth < 1 or max_depth > 10:
        raise ValueError("max_depth must be between 1 and 10.")

    index_data = load_index(project_id)
    graph = load_graph(project_id)

    if not index_data.get("symbols"):
        raise ValueError("Project has no indexed symbols.")

    diff_result = parse_unified_diff(diff_text)
    if not diff_result["files"]:
        raise ValueError(
            "No changed files found. Please provide a valid unified Git diff."
        )

    project = get_project(project_id)
    if project:
        root = get_working_copy(project)
        baseline = index_revision(project_id, root, "baseline")
        working = index_revision(project_id, root, "working")
        revision_mapping = map_diff_lines(diff_result, baseline, working)
        atomic_changes = [item.model_dump(mode="json") for item in extract_changes(baseline, working)]
    else:
        revision_mapping, atomic_changes = {"mapped": [], "module_level": []}, []

    return analyze_diff_against_graph(
        project_id=project_id,
        diff_text=diff_text,
        index_data=index_data,
        graph=graph,
        max_depth=max_depth,
        revision_mapping=revision_mapping,
        atomic_changes=atomic_changes,
    )
