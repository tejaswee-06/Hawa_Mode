# Data contracts & team handoff

Field lists are enforced in code by `backend/contracts.py` and by tests.

## 1. Graph (`graph.json`, `graph.graphml`, `graph_meta.json`) — consumer: Tejaswee (routing)
`graph.json` = `{meta, nodes:[{id,lat,lon}], edges:[…]}`. Directed multigraph; parallel edges distinguished by `key`.
Edge keys: `edge_id` (`"{u}-{v}-{key}"`, stable for a given OSM snapshot), `u, v, key, geometry` (GeoJSON LineString, lon/lat), `highway, name, oneway, access, maxspeed, road_class, length_m, speed_kph, travel_time_s, road_multiplier, pm25_base_ug_m3, pm25_edge_ug_m3, exposure_cost, data_quality_flag`.
- `travel_time_s = length_m / (speed_kph/3.6)` (modelled free-flow). `pm25_*` and `exposure_cost` are `null` in the static topology until an environment snapshot is attached.
- `data_quality_flag`: comma list of `geometry_synthesized, road_class_fallback, mixed_highway_tags, pm25_unassigned, pm25_missing, low_spatial_resolution, invalid_length`.
- `meta.routing_bounds`: `v_max_kph` (use for both heuristics), `c_min_ug_m3`, `pm25_fully_covered`, **`safe_c_min_ug_m3`** (0.0 unless every edge has PM2.5 ⇒ zero heuristic).
- Python loaders without osmnx: `backend.geospatial.graph_export.load_graph_json(path)` → `networkx.MultiDiGraph` (NaN for unassigned). GraphML: `load_graphml_typed(path)` (plain `ox.load_graphml` returns numerics as strings).
- Attach a snapshot: `backend.exposure.edge_environment.attach_environment(G, records, valid_time)` (IDW over *valid* anchors × multiplier; edges stay NaN/`pm25_missing` if nothing usable) and `edge_environment_export(...)` for a per-snapshot sidecar keyed by `edge_id`.
- Missing PM2.5 policy exposed to routing: edge stays NaN; router must pick (exclude / conservative fallback + flag) and surface it. Never zero.

## 2. Normalized environmental record — consumers: Shreya (ML/departure), Tejaswee, Sohana (status panel)
JSON object per (anchor, hour): `schema_version, corridor_id, anchor_id, source ("open-meteo-cams"), retrieved_at (UTC Z), valid_time ("2026-12-20T08:00:00+05:30"), valid_time_utc, latitude, longitude, resolved_latitude, resolved_longitude, pm2_5_ug_m3 (float|null), weather {temperature_2m|relative_humidity_2m|wind_speed_10m|wind_direction_10m|pressure_msl: {value|null, unit}}, quality_flag (valid|missing|invalid|stale), flags[], model_domain ("cams_global"), model_resolution {spatial_km_approx:45, temporal, provenance}`.
Locations: S3 `curated/dt=YYYY-MM-DD/hour=HH/snapshot.jsonl` (UTC retrieval hour), pointer `curated/latest.json`. Sample (synthetic): `data/fixtures/normalized_snapshot_SYNTHETIC.jsonl`.
Rules: use only `quality_flag == "valid"` for routing/scoring; `stale` rows keep their value for audit but must be excluded; the UI must show `model_resolution` + `low-spatial-resolution`.

## 3. DynamoDB hot cache — consumer: route Lambda
Table `hawa-mode-env-snapshots`: `PK = CORRIDOR#BANDRA_GOREGAON#ANCHOR#A03`, `SK = FORECAST#2026-12-20T08:00:00+05:30` (fixed +05:30 ⇒ lexicographic = chronological, so `between` queries work). Attributes: `pm25` (number|NULL), `weather`, `source`, `retrievedAt`, `expiresAt` (epoch seconds, TTL), `qualityFlag`, `flags`, `validTimeUtc`, `modelDomain`, `modelResolution`. IAM for the route Lambda (Tejaswee) needs `dynamodb:Query/GetItem` on the table + `s3:GetObject` on `graphs/*`. **Check `expiresAt` yourself** — use `DynamoStore.query_window(anchor, start, end, now)`.

## 4. Anchors
`A01…A05` evenly spaced Bandra West (19.0596, 72.8295) → Goregaon West (19.1650, 72.8450); `A03` = midpoint. Defined in `backend/config.py`.

## 5. Who consumes what
- **Tejaswee:** `graph.json`/`graphml`, `graph_meta.json` (`graph_version`, `routing_bounds`), `attach_environment`, `route_exposure`/`time_dependent_route_exposure`, DynamoDB/curated snapshot.
- **Sohana:** `curated/latest.json` (freshness), a `/forecast/status` response can be built from `DynamoStore` (anchors, timestamps, flags); sample data in `data/fixtures/`; must show OSM attribution (`meta.attribution`) + model-resolution caveat.
- **Shreya:** curated JSONL (time series per anchor; `past_days` can be raised via `HAWA_PAST_DAYS` ≤ 92 — inspect real coverage, archived forecasts are not independent ground truth), `data/fixtures/normalized_snapshot_SYNTHETIC.jsonl` for harness development, `route_exposure` for departure scoring.
