
import json
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import networkx as nx
from networkx.readwrite import json_graph

from app.config import settings
from app.graph.graph_builder import build_dependency_graph
from app.storage.layout import get_storage_layout


class GraphStore(Protocol):
    """Persistence boundary allowing JSON storage to be replaced without API changes."""
    def save(self, project_id: str, graph: nx.DiGraph) -> Path: ...
    def load(self, project_id: str) -> nx.DiGraph: ...


class JsonGraphStore:
    def save(self, project_id: str, graph: nx.DiGraph) -> Path:
        return _save_json_graph(project_id, graph)

    def load(self, project_id: str) -> nx.DiGraph:
        graph_path = get_storage_layout().existing_graph(project_id)
        if not graph_path.exists():
            raise FileNotFoundError("Dependency graph has not been built yet.")
        stat = graph_path.stat()
        return _load_graph_cached(project_id, str(graph_path), (stat.st_mtime_ns, stat.st_size))


@lru_cache(maxsize=settings.artifact_cache_size)
def _load_graph_cached(
    project_id: str, path: str, fingerprint: tuple[int, int]
) -> nx.DiGraph:
    del project_id, fingerprint
    with Path(path).open("r", encoding="utf-8") as file:
        return json_graph.node_link_graph(json.load(file), directed=True)


GRAPH_STORE: GraphStore = JsonGraphStore()


def _save_json_graph(project_id: str, graph: nx.DiGraph) -> Path:
    graph_path = get_storage_layout().graph(project_id)
    graph_dir = graph_path.parent
    graph_dir.mkdir(parents=True, exist_ok=True)

    temporary_path = graph_path.with_suffix(".tmp")

    graph_data = json_graph.node_link_data(graph)

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(graph_data, file, indent=2)

    temporary_path.replace(graph_path)
    _load_graph_cached.cache_clear()

    return graph_path


def load_graph(project_id: str) -> nx.DiGraph:
    return GRAPH_STORE.load(project_id)


def save_graph(project_id: str, graph: nx.DiGraph) -> Path:
    return GRAPH_STORE.save(project_id, graph)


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
