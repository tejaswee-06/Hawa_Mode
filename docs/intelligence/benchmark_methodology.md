# 5. Benchmark methodology

**Fairness.** Identical graph, PM2.5 snapshot, OD pairs, speed assumptions and configuration for both objectives. Road multipliers are the masterplan's initial values and were **not tuned** on the OD set.

**Metrics** (recomputed from edge data, never trusted from the adapter): improvement `(F−G)/F×100`; time penalty `G_time − F_time` (min and %); route distance; coverage; latency; A* nodes explored; failure rate (unreachable + excluded) and missing-data rate. Aggregates: mean/median/p95, lower-exposure / no-meaningful-difference / higher-exposure shares (tolerance ±1 % default). Negative cases are counted and never hidden.

**Standalone adapter (SYNTHETIC).** `SyntheticCorridorGraph`: seeded 29×14 grid over the Bandra–Goregaon bounding box, 20 % one-way minor roads, class speeds/multipliers from the masterplan, IDW synthetic PM2.5 from three anchors, 3 % of edges lacking data → conservative fallback (p90 of valid values, flagged `valid:false`). A* heuristics per masterplan §10: `h_fast = haversine/v_max`; `h_clean = C_min·haversine/v_max` (0 if C_min is 0). Every run verifies A* = Dijkstra cost on 25 pairs; tests verify it on 60 more plus consistency of both heuristics.

**Finding worth defending.** Exposure per km ∝ `multiplier / speed` = 0.0467, 0.0479, 0.0475, 0.0469 h/km for primary/secondary/tertiary/residential — within 2.7 %. With the masterplan's assumptions, road-class choice barely changes exposure per km, so Red-vs-Green differences come from route length and spatial variation of the base field. Say this proactively to judges.

**Plugging in the real router.** POST `/benchmark/run` with `source:"records"` (or `scripts/run_benchmark.py --records file.json`):
```json
{"meta":{"data_kind":"external","adapter":"team-router","graph_version":"…","seed":42,"snapshot":{"timestamp":"…"}},
 "records":[{"od_id":"OD001","origin":{"lat":19.06,"lon":72.83},"destination":{"lat":19.16,"lon":72.85},"latency_ms":41.2,"failure_reason":null,
   "fastest":{"nodes_explored":812,"edges":[{"edge_id":"u->v","length_m":512.3,"travel_time_s":61.5,"concentration_ug_m3":57.1,"valid":true}]},
   "green":{"nodes_explored":1430,"edges":[…]}}]}
```
`concentration_ug_m3: null` = missing (OD excluded, counted); `valid:false` with a value = fallback used (coverage reduced, value kept).

**Latency** is machine-dependent and measured around snap + both searches with data in memory; all other columns are bit-reproducible for a seed.
