
import json
from pathlib import Path

import networkx as nx
from networkx.readwrite import json_graph

from app.graph.graph_builder import build_dependency_graph
from app.storage.layout import get_storage_layout


def save_graph(project_id: str, graph: nx.DiGraph) -> Path:
    graph_path = get_storage_layout().graph(project_id)
    graph_dir = graph_path.parent
    graph_dir.mkdir(parents=True, exist_ok=True)

    temporary_path = graph_path.with_suffix(".tmp")

    graph_data = json_graph.node_link_data(graph)

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(graph_data, file, indent=2)

    temporary_path.replace(graph_path)

    return graph_path


def load_graph(project_id: str) -> nx.DiGraph:
    graph_path = get_storage_layout().existing_graph(project_id)

    if not graph_path.exists():
        raise FileNotFoundError("Dependency graph has not been built yet.")

    with graph_path.open("r", encoding="utf-8") as file:
        graph_data = json.load(file)

    return json_graph.node_link_graph(graph_data, directed=True)


def build_and_save_graph(project_id: str) -> dict:
    index_path = get_storage_layout().existing_index(project_id)

    if not index_path.exists():
        raise FileNotFoundError("Index this project before building its graph.")

    with index_path.open("r", encoding="utf-8") as file:
        index_data = json.load(file)

    graph = build_dependency_graph(index_data)
    save_graph(project_id, graph)

    node_counts = {}
    for _, attributes in graph.nodes(data=True):
        node_type = attributes.get("node_type", "unknown")
        node_counts[node_type] = node_counts.get(node_type, 0) + 1

    edge_counts = {}
    for _, _, attributes in graph.edges(data=True):
        relation = attributes.get("relation", "unknown")
        edge_counts[relation] = edge_counts.get(relation, 0) + 1

    return {
        "status": "completed",
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
        "node_counts": node_counts,
        "edge_counts": edge_counts,
        "resolution": graph.graph.get("statistics", {}),
    }
