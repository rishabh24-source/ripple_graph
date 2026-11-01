
from app.indexing.indexing_service import load_index
from app.graph.graph_service import load_graph

from app.impact.diff_parser import parse_unified_diff
from app.impact.symbol_mapper import map_changed_lines_to_symbols
from app.impact.impact_analyzer import analyze_symbol_impact


def analyze_code_change(
    project_id: str,
    diff_text: str,
    max_depth: int = 3,
) -> dict:

    if not diff_text or not diff_text.strip():
        raise ValueError("Git diff cannot be empty.")

    if max_depth < 1 or max_depth > 10:
        raise ValueError("max_depth must be between 1 and 10.")

    # 1. Load existing project data.
    index_data = load_index(project_id)
    graph = load_graph(project_id)

    if not index_data.get("symbols"):
        raise ValueError("Project has no indexed symbols.")

    # 2. Parse the submitted Git diff.
    diff_result = parse_unified_diff(diff_text)

    if not diff_result["files"]:
        raise ValueError(
            "No changed files found. Please provide a valid unified Git diff."
        )

    # 3. Map changed lines to symbols.
    mapping_result = map_changed_lines_to_symbols(
        diff_result,
        index_data,
    )

    changed_symbols = mapping_result["changed_symbols"]

    # 4. Analyze each changed symbol.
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

                # Retain the shortest discovered path.
                if impact["hop_distance"] < existing["hop_distance"]:
                    existing["hop_distance"] = impact["hop_distance"]
                    existing["impact_type"] = impact["impact_type"]

                # Preserve evidence from all changed symbols.
                existing["evidence"].extend(
                    impact.get("evidence", [])
                )

    # 5. Deduplicate evidence.
    impacts = list(combined_impacts.values())

    for impact in impacts:
        unique_evidence = {
            (
                item.get("file"),
                item.get("line"),
                item.get("expression"),
            ): item
            for item in impact.get("evidence", [])
        }

        impact["evidence"] = list(unique_evidence.values())

    # 6. Sort by dependency distance.
    impacts.sort(
        key=lambda item: (
            item["hop_distance"],
            item.get("qualified_name") or "",
        )
    )

    # 7. Collect affected files.
    affected_files = sorted({
        impact["file"]
        for impact in impacts
        if impact.get("file")
    })

    # Include files containing the changed symbols.
    changed_files = sorted({
        symbol["file"]
        for symbol in changed_symbols
    })

    direct_count = sum(
        1 for item in impacts
        if item["hop_distance"] == 1
    )

    transitive_count = sum(
        1 for item in impacts
        if item["hop_distance"] > 1
    )

    return {
        "project_id": project_id,
        "status": "completed",

        "change_summary": {
            "files_changed": diff_result["files_changed"],
            "added_lines": diff_result["summary"]["added_lines"],
            "deleted_lines": diff_result["summary"]["deleted_lines"],
            "changed_symbols": len(changed_symbols),
            "unmapped_changes": mapping_result[
                "unmapped_change_count"
            ],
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

        "affected_files": affected_files,
        "impacts": impacts,

        "unmapped_changes": mapping_result["unmapped_changes"],
    }
