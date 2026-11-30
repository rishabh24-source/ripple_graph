"""Versioned graph helpers and deterministic reverse impact traversal."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable

import networkx as nx

from .models import AnalysisConfig

CONFIDENCE_DEFAULTS = {"exact": 1.0, "import": 0.9, "inheritance": 0.8, "cha": 0.5, "dynamic": 0.0}
"""Central confidence policy; callers may override an individual edge explicitly."""


def add_edge(graph: nx.DiGraph, source: str, target: str, relation: str, *, resolution: str = "exact", evidence: Iterable[dict[str, object]] = ()) -> None:
    """Add normalized edge metadata required by graph-v2 consumers."""
    graph.add_edge(source, target, relation=relation, confidence=CONFIDENCE_DEFAULTS[resolution], resolution=resolution, evidence=sorted(evidence, key=repr))


def graph_summary(graph: nx.DiGraph) -> dict[str, object]:
    edges = list(graph.edges(data=True))
    resolutions: dict[str, int] = {}
    relations: dict[str, int] = {}
    unresolved = 0
    for _, _, data in edges:
        relation = data.get("relation", "unknown")
        resolution = data.get("resolution", "exact")
        relations[relation] = relations.get(relation, 0) + 1
        resolutions[resolution] = resolutions.get(resolution, 0) + 1
        unresolved += resolution == "dynamic"
    return {"version": 2, "edge_counts": dict(sorted(relations.items())), "resolution_counts": dict(sorted(resolutions.items())), "unresolved_ratio": unresolved / len(edges) if edges else 0.0}


def reverse_impact(graph: nx.DiGraph, target: str, config: AnalysisConfig | None = None) -> list[dict[str, object]]:
    """Walk incoming configured relations, retaining all shortest parent evidence in cycles."""
    config = config or AnalysisConfig()
    allowed = {"CALLS"}
    if config.include_import_edges:
        allowed.add("IMPORTS")
    if config.include_inheritance_edges:
        allowed.add("INHERITS")
    distance = {target: 0}
    paths: dict[str, list[list[dict[str, object]]]] = {target: [[]]}
    queue = deque([target])
    while queue:
        node = queue.popleft()
        if distance[node] >= config.max_depth:
            continue
        for predecessor in sorted(graph.predecessors(node)):
            edge = graph[predecessor][node]
            if edge.get("relation") not in allowed:
                continue
            step = {"source": predecessor, "target": node, "relation": edge.get("relation"), "confidence": edge.get("confidence", 1.0), "evidence": edge.get("evidence", edge.get("call_sites", []))}
            next_distance = distance[node] + 1
            candidate_paths = [path + [step] for path in paths[node]]
            if predecessor not in distance:
                distance[predecessor], paths[predecessor] = next_distance, candidate_paths
                queue.append(predecessor)
            elif distance[predecessor] == next_distance:
                paths[predecessor].extend(candidate_paths)
    result = []
    for node in sorted(set(distance) - {target}, key=lambda x: (distance[x], x)):
        all_paths = sorted(paths[node], key=repr)
        best = max(all_paths, key=lambda path: (sum(float(step["confidence"]) for step in path), repr(path)))
        result.append({"node_id": node, "distance": distance[node], "shortest_paths": all_paths, "best_confidence_path": best})
    return result
