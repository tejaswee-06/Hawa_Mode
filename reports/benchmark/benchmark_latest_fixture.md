# Hawa Mode benchmark (fixture mode)

> **FIXTURE/SYNTHETIC DATA: these numbers exercise the code only. They are NOT Mumbai results.**

## Configuration

| Key | Value |
|---|---|
| seed | 42 |
| n_pairs | 100 |
| min_od_straight_line_m | 1000.0 |
| tolerance_relative | 0.1 |
| departure_utc | 2026-12-19T22:23:08Z |
| graph_version | f93e3c284147 |
| graph_source | osm-xml FIXTURE (synthetic_corridor_FIXTURE.osm) |
| snapshot_retrieved_at | 2026-12-19T22:23:08Z |
| snapshot_sources | ['SYNTHETIC-FIXTURE'] |
| road_multipliers | data/config/road_model.json (unchanged) |

## Results

| Metric | Value |
|---|---|
| Pairs sampled / succeeded | 100 / 100 |
| Failure rate | 0.000 |
| Same-route share | 0.150 |
| Exposure change % (frozen objective) mean / median | 5.19 / 2.31 |
| Exposure change % (time-dependent) mean / median | 4.60 / 1.28 |
| Negative cases (time-dependent) | 11 |
| Lower-exposure share (frozen / time-dep.) | 0.850 / 0.740 |
| No-meaningful-difference share (frozen / time-dep.) | 0.830 / 0.840 |
| Time penalty min mean / median | 5.71 / 4.42 |
| Time penalty % mean / median | 37.21 / 41.76 |
| Latency ms p50 / p95 | 0.38 / 0.63 |
| A* explored nodes fastest mean / median / p95 | 51.0 / 37.0 / 134.1 |
| A* explored nodes cleanest mean / median / p95 | 100.0 / 82.0 / 213.0 |
| Coverage (time) fastest / cleanest mean | 1.000 / 1.000 |
| A* = Dijkstra (fastest) | 100 / 100 |
| A* = Dijkstra (cleanest) | 100 / 100 |
| Dijkstra explored nodes fastest / cleanest mean | 124.9 / 123.9 |

Latency boundary: route engine only (fastest A* + cleanest A* + both evaluations); data already cached.
