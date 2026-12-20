# data/fixtures — TEST / DEMO DATA ONLY (not real Mumbai observations)

| File | What it is |
|---|---|
| `synthetic_corridor_FIXTURE.osm` | Invented OSM XML street grid over the corridor bbox (scripts/make_fixtures.py) |
| `graph_FIXTURE/` | That XML run through the REAL OSMnx extraction pipeline; `meta.is_fixture = true` |
| `open_meteo_*_SYNTHETIC.json` | Synthetic Open-Meteo-shaped responses (Rahul) for offline collector/normalizer tests |
| `normalized_snapshot_SYNTHETIC.jsonl` | Synthetic canonical records (Rahul) |
| `mini_corridor.osm`, `graph_RAHUL_MINI_FIXTURE/` | Rahul's 5-node fixture |
| `tejaswee_diamond_graph_SYNTHETIC.json` | Tejaswee's 4-node schema-v1 graph (loader compatibility test) |

Never present any of these values as Mumbai measurements.
