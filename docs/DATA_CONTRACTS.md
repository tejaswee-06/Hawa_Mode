# Data contracts (single source of truth: `backend/contracts/schemas.py`)

## 1. Graph — `data/graph/graph.json` (producer: Rahul's extraction; consumer: unified loader)
`{meta, nodes: [{id, lat, lon}], edges: [...]}`, a directed multigraph. Each edge has:
`edge_id` (`"{u}-{v}-{key}"`), `u, v, key`, `geometry` (GeoJSON LineString, lon/lat), `highway, name, oneway, access, maxspeed, road_class, length_m, speed_kph, travel_time_s, road_multiplier, pm25_base_ug_m3, pm25_edge_ug_m3, exposure_cost, data_quality_flag`.

- `pm25_*` and `exposure_cost` are `null` in the static topology. PM2.5 is attached per request from the snapshot.
- `meta` holds `graph_version`, `extracted_at`, `osm_query_date`, `bounding_polygon_wkt`, `osmnx_version`, `attribution`, `routing_bounds`, `validation`, and `is_fixture`.
- `graph.graphml` (OSMnx) and `graph_edges.geojson` are exported alongside.
- The loader also accepts Tejaswee's schema-v1 (`{schema_version: 1, nodes: [{id, x, y}], ...}`).

## 2. Canonical environmental record (one per anchor × hour)
| Field | Rule |
|---|---|
| `source` | provider/model label, `open-meteo-cams` (`SYNTHETIC-FIXTURE` only in fixture mode) |
| `retrieved_at` | UTC `...Z` time of the HTTP fetch |
| `valid_time` / `valid_time_utc` | Asia/Kolkata `+05:30` and UTC `Z` |
| `latitude`, `longitude` | requested anchor; `resolved_latitude/longitude` = model cell returned by the provider |
| `pm2_5_ug_m3` | float ≥ 0 or `null` (never 0 for missing) |
| `weather` | `{temperature_2m, relative_humidity_2m, wind_speed_10m, wind_direction_10m, pressure_msl}` each `{value, unit}` |
| `quality_flag` | `valid` \| `missing` \| `stale` \| `fallback` \| `invalid` |
| `quality_flags` | detail list, always includes `low-spatial-resolution` |
| `model_domain` | `cams_global` |
| `resolution` | `{spatial_km_approx: 45, temporal: "3-hourly native, served hourly", provenance}` |

Plus `schema_version`, `corridor_id`, `anchor_id`. Locations:
- raw: `raw/{air_quality|weather}/dt=YYYY-MM-DD/hour=HH/*.json` and `raw/manifests/.../manifest.json`
- curated: `curated/dt=.../hour=.../snapshot.jsonl` and `curated/latest.json`

## 3. Snapshot store
- SQLite table `env_records(corridor_id, anchor_id, valid_time_utc PK, ..., expires_at, record_json)`. A newer retrieval wins on upsert.
- DynamoDB: `PK = CORRIDOR#BANDRA_GOREGAON#ANCHOR#A03`, `SK = FORECAST#<local ISO>`. The item also carries `anchorId, latitude, longitude, validTime, pm25/pm2_5, retrievedAt, expiresAt (TTL), qualityFlag(s), record` (the full canonical JSON).
- Readers always check expiry themselves. Staleness (`HAWA_STALE_AFTER_HOURS`) is re-checked at read time.

## 4. Anchors
`A01–A05`, evenly spaced from Bandra West (19.0596, 72.8295) to Goregaon West (19.1650, 72.8450). They usually fall in one ~45 km CAMS cell (reported as `distinct_model_cells`).
