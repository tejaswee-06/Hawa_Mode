"""100-OD benchmark harness on the FIXTURE graph + SYNTHETIC snapshot (code verification only)."""
from datetime import datetime, timezone

from backend.benchmark.od_benchmark import run_benchmark, sample_od_pairs
from backend.exposure.environment import EnvironmentField
from backend.ingestion.synthetic import synthetic_records

NOW = datetime(2026, 12, 20, 3, 30, tzinfo=timezone.utc)


def test_100_pair_benchmark_is_reproducible_and_optimal(fixture_graph):
    env = EnvironmentField.from_records(synthetic_records(NOW, 2, 8), NOW, 6).bind(fixture_graph)
    a = run_benchmark(fixture_graph, env, NOW.timestamp(), n_pairs=100, seed=42, data_mode="fixture")
    s = a["summary"]
    assert s["pairs_sampled"] == 100 and s["pairs_succeeded"] == 100 and s["failure_rate"] == 0
    dv = s["dijkstra_verification"]
    assert dv["fastest_optimal_pairs"] == 100 and dv["cleanest_optimal_pairs"] == 100
    assert s["astar_explored_nodes"]["fastest"]["mean"] <= dv["dijkstra_explored_nodes"]["fastest"]["mean"]
    assert a["is_fixture"] and "NOT Mumbai" in a["warning"] and a["config"]["seed"] == 42
    for key in ("time_penalty_min", "latency_ms", "coverage_time_fraction", "frozen_snapshot_objective"):
        assert key in s
    assert s["frozen_snapshot_objective"]["negative_cases"] == 0       # A* objective can never be worse
    assert sample_od_pairs(fixture_graph, 100, 42, 1000) == sample_od_pairs(fixture_graph, 100, 42, 1000)
