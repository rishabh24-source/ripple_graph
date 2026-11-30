
from collections import deque

import networkx as nx


def analyze_symbol_impact(
    graph: nx.DiGraph,
    symbol_id: str,
    max_depth: int = 3,
) -> dict:
    """
    Find functions and modules that may be affected
    when a particular symbol changes.

    CALLS edges point from caller to callee.
    Therefore, impact travels backwards through
    incoming CALLS edges.
    """

    target_node = f"symbol:{symbol_id}"

    if target_node not in graph:
        raise ValueError(
            f"Symbol '{symbol_id}' was not found in the graph."
        )

    target_attributes = graph.nodes[target_node]

    if target_attributes.get("node_type") != "symbol":
        raise ValueError("The requested node is not a symbol.")

    # BFS queue: (current node, distance from changed symbol)
    queue = deque([(target_node, 0)])

    # Track shortest discovered distance.
    visited = {target_node: 0}

    impacts = []

    while queue:

        current_node, current_depth = queue.popleft()

        if current_depth >= max_depth:
            continue

        # Find callers of the current function.
        for predecessor in graph.predecessors(current_node):

            edge_attributes = graph[
                predecessor
            ][current_node]

            # Ignore containment and import relationships.
            if edge_attributes.get("relation") != "CALLS":
                continue

            next_depth = current_depth + 1

            if predecessor in visited:
                continue

            visited[predecessor] = next_depth

            attributes = graph.nodes[predecessor]

            impacts.append({
                "node_id": predecessor,
                "node_type": attributes.get("node_type"),
                "name": attributes.get("name")
                    or attributes.get("label"),
                "qualified_name": attributes.get(
                    "qualified_name"
                ),
                "symbol_id": attributes.get("symbol_id"),
                "file": attributes.get("file"),
                "line_start": attributes.get("line_start"),
                "line_end": attributes.get("line_end"),
                "hop_distance": next_depth,
                "impact_type": (
                    "direct"
                    if next_depth == 1
                    else "transitive"
                ),
                "evidence": edge_attributes.get(
                    "call_sites", []
                ),
            })

            queue.append((predecessor, next_depth))

    # Collect distinct affected files.
    affected_files = sorted({
        item["file"]
        for item in impacts
        if item.get("file")
    })

    direct_count = sum(
        1 for item in impacts
        if item["hop_distance"] == 1
    )

    transitive_count = sum(
        1 for item in impacts
        if item["hop_distance"] > 1
    )

    impacts.sort(
        key=lambda item: (
            item["hop_distance"],
            item.get("qualified_name") or "",
        )
    )

    return {
        "changed_symbol": {
            "symbol_id": symbol_id,
            "name": target_attributes.get("name"),
            "qualified_name": target_attributes.get(
                "qualified_name"
            ),
            "file": target_attributes.get("file"),
            "line_start": target_attributes.get("line_start"),
            "line_end": target_attributes.get("line_end"),
        },
        "analysis": {
            "max_depth": max_depth,
            "affected_entities": len(impacts),
            "direct_dependencies": direct_count,
            "transitive_dependencies": transitive_count,
            "affected_files": len(affected_files),
        },
        "affected_files": affected_files,
        "impacts": impacts,
    }
