import networkx as nx

from app.impact.change_impact_service import _compute_risk_score


def test_compute_risk_score_empty():
    graph = nx.DiGraph()
    res = _compute_risk_score([], graph)
    assert res["score"] == 0
    assert res["level"] == "none"


def test_compute_risk_score_untested_direct_impact():
    graph = nx.DiGraph()
    graph.add_node("symbol:a", node_type="symbol", name="a", symbol_id="a")
    graph.add_node("symbol:b", node_type="symbol", name="b", symbol_id="b")
    graph.add_node("symbol:c", node_type="symbol", name="c", symbol_id="c")
    graph.add_edge("symbol:a", "symbol:b", relation="CALLS")
    graph.add_edge("symbol:c", "symbol:b", relation="CALLS")

    impacts = [
        {"node_id": "symbol:b", "node_type": "symbol", "symbol_id": "b", "name": "b", "hop_distance": 1}
    ]
    res = _compute_risk_score(impacts, graph)
    # hop=1 (0.4), max in-degree=2 -> log(3)/log(3)=1.0 (0.3), untested (0.3) => 100.0
    assert res["score"] == 100.0
    assert res["level"] == "critical"
    assert res["impacts"][0]["risk_score"] == 100.0


def test_compute_risk_score_tested_reduces_score():
    graph = nx.DiGraph()
    graph.add_node("symbol:fn", node_type="symbol", name="fn", symbol_id="fn")
    graph.add_node("symbol:test_fn", node_type="symbol", name="test_fn", symbol_id="test_fn")
    graph.add_edge("symbol:test_fn", "symbol:fn", relation="CALLS")

    impacts = [
        {"node_id": "symbol:fn", "node_type": "symbol", "symbol_id": "fn", "name": "fn", "hop_distance": 2},
        {"node_id": "symbol:test_fn", "node_type": "symbol", "symbol_id": "test_fn", "name": "test_fn", "hop_distance": 3},
    ]
    res = _compute_risk_score(impacts, graph)
    # Tested (w_t=0), hop=2 (0.2), hop=3 (0.133) -> score < 60
    assert res["score"] < 60.0
    assert res["level"] in {"medium", "high"}
