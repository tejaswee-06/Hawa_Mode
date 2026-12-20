import networkx as nx
import pytest

from backend.routing.astar import (
    astar_search,
    build_objective_digraph,
    cleanest_heuristic,
    fastest_heuristic,
)


def make_graph():
    graph = nx.MultiDiGraph()
    graph.add_node("A", x=72.800, y=19.000)
    graph.add_node("B", x=72.810, y=19.000)
    graph.add_node("C", x=72.810, y=19.009)
    graph.add_node("D", x=72.820, y=19.000)
    for u, v, length, speed, concentration in [
        ("A", "B", 1060, 30, 98), ("B", "D", 1060, 30, 98),
        ("A", "C", 1500, 16, 15), ("C", "D", 1500, 16, 15),
    ]:
        time_s = length / (speed / 3.6)
        graph.add_edge(u, v, length_m=length, speed_kph=speed,
                       travel_time_s=time_s, pm25_edge=concentration,
                       exposure_cost=concentration * time_s / 60)
    return graph


def test_fastest_astar_matches_dijkstra():
    graph = build_objective_digraph(make_graph(), weight="travel_time_s")
    heuristic = fastest_heuristic(graph, "D")
    result = astar_search(graph, "A", "D", weight="travel_time_s", heuristic=heuristic)
    expected = nx.shortest_path_length(graph, "A", "D", weight="travel_time_s")
    assert result["cost"] == pytest.approx(expected)
    assert result["nodes"] == ["A", "B", "D"]


def test_cleanest_astar_matches_dijkstra_and_uses_clean_alternative():
    graph = build_objective_digraph(make_graph(), weight="exposure_cost")
    heuristic = cleanest_heuristic(graph, "D")
    result = astar_search(graph, "A", "D", weight="exposure_cost", heuristic=heuristic)
    expected = nx.shortest_path_length(graph, "A", "D", weight="exposure_cost")
    assert result["cost"] == pytest.approx(expected)
    assert result["nodes"] == ["A", "C", "D"]


def test_parallel_edge_keeps_minimum_objective_cost():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", key=0, cost=9, tag="slow")
    graph.add_edge("A", "B", key=1, cost=3, tag="fast")
    collapsed = build_objective_digraph(graph, weight="cost")
    assert collapsed["A"]["B"]["cost"] == 3
    assert collapsed["A"]["B"]["tag"] == "fast"


def test_astar_raises_when_no_path():
    graph = nx.DiGraph()
    graph.add_node("A", x=0, y=0)
    graph.add_node("B", x=1, y=1)
    with pytest.raises(nx.NetworkXNoPath):
        astar_search(graph, "A", "B", weight="cost", heuristic=lambda _: 0)


def test_negative_edge_cost_is_rejected():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", cost=-1)
    with pytest.raises(ValueError):
        build_objective_digraph(graph, weight="cost")
