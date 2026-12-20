# Hawa Mode — Tejaswee Workstream

**Scope:** geospatial graph export notebook, IDW pollution estimation, OSM road-class weights, fastest/lowest-exposure A* routing, route exposure metrics, and API Gateway/Lambda route endpoint.

This package is designed to integrate with Rahul's Open-Meteo ingestion pipeline and Sohana's Next.js frontend. It does not implement their collector, UI, ML training, departure-window ranking, or Bedrock advisory.

## 1. What is included

```text
Hawa_Mode_Tejaswee/
├── RUN_HAWA_MODE.bat              # double-click Windows launcher
├── START_HAWA_MODE.bat            # setup/menu implementation
├── WINDOWS_QUICK_START.md         # Windows run instructions
├── backend/
│   ├── geospatial/01_osm_graph.ipynb  # OSM drive graph download + graph.json export
│   ├── geospatial/graph_loader.py     # strict schema-v1 graph JSON loader
│   ├── exposure/idw.py                # IDW and haversine distance
│   ├── exposure/road_weights.py       # agreed multipliers and speeds
│   ├── exposure/route_exposure.py     # route metrics and geometry
│   ├── routing/astar.py               # objective graphs and two A* heuristics
│   ├── routing/route_service.py       # end-to-end route comparison service
│   └── api/lambda_handler.py          # API Gateway HTTP API Lambda handler
├── assets/                            # clearly synthetic local test fixtures
├── contracts/                         # Rahul and Sohana integration contracts
├── docs/                              # assumptions and limitations
├── scripts/run_local_demo.py          # local synthetic end-to-end demo
├── scripts/package_lambda.py          # Lambda dependency packaging
├── tests/                             # automated tests
└── template.yaml                      # optional AWS SAM deployment template
```

## 2. Requirements

- Python 3.11+ for local development.
- AWS Lambda runtime `python3.13` is specified in the deployment template (verify the runtime is available in the selected AWS region at deployment time).
- For the API engine: `networkx` and `boto3`.
- For the OSM notebook: OSMnx 2.x, Jupyter and Matplotlib.

### Create a virtual environment (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

If PowerShell blocks activation, use Command Prompt:

```cmd
py -3.11 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

For the graph notebook, also install:

```powershell
pip install -r requirements-geospatial.txt
```

Open `backend/geospatial/01_osm_graph.ipynb` in VS Code, select the `.venv` Python kernel, and run cells top to bottom. It calls OpenStreetMap/Overpass; that download needs working internet and may take time. Inspect the graph before sharing it.


## 2A. Windows one-click launcher (recommended)

If you are on Windows, double-click `RUN_HAWA_MODE.bat` (or `START_HAWA_MODE.bat`) in the extracted project folder. It opens the Hawa Mode launcher menu:

1. **First-time setup + open OSM graph notebook** — creates `.venv`, installs backend/test/geospatial/Jupyter dependencies, then opens `backend\geospatial\01_osm_graph.ipynb` in VS Code (or the Windows file association).
2. **Run local Red vs Green demo** — runs the synthetic fixture only; it does not download Mumbai data.
3. **Run automated tests** — executes `pytest`.
4. **Build AWS Lambda deployment ZIP** — creates `build\hawa-mode-route-lambda.zip` using the installed NetworkX package.
5. **Open project folder** — opens VS Code if its `code` command is on PATH, otherwise File Explorer.
6. Exit.

The first setup requires an internet connection and a supported Python installation (3.11, 3.12 or 3.13). It installs `requirements-dev.txt` and `requirements-geospatial.txt`, including OSMnx, JupyterLab and `ipykernel`. Select the `.venv` interpreter/kernel in VS Code if prompted. The launcher does **not** automatically download the road graph, call AWS, deploy Lambda, or create billable cloud resources. Review and run notebook cells yourself.

If Windows SmartScreen or antivirus asks about the `.bat`, inspect the file contents before allowing it. The launcher only creates a local Python virtual environment, installs the listed Python packages, and runs the selected local command.

## 3. Run the local end-to-end test fixture

From the repository root:

```powershell
python scripts/run_local_demo.py
```

This reads `assets/sample_graph.json` and `assets/sample_environmental_samples.json`, prints Red-vs-Green route metrics, and writes `assets/demo_route_result.json`.

**The fixture is synthetic.** It is deliberately constructed to exercise both route objectives. It is not actual Bandra–Goregaon road or pollution data.

## 4. Run tests

```powershell
python -m pytest -q
```

The tests verify IDW arithmetic/validation, road-class weights, A* against Dijkstra, parallel-edge handling, JSON graph loading, route comparison, and JSON serializability.

## 5. OSM graph extraction and S3 handoff

The notebook exports:

- `data/bandra_goregaon_drive.graphml` — OSMnx-native graph for inspection/reproducibility.
- `data/graph.json` — portable graph schema read by the Lambda.

Graph JSON contract:

```json
{
  "schema_version": 1,
  "crs": "EPSG:4326",
  "metadata": {},
  "nodes": [{"id": "node-id", "x": 72.84, "y": 19.05}],
  "edges": [{
    "u": "node-a", "v": "node-b", "key": "0",
    "length_m": 125.0, "highway": "primary",
    "geometry": [[72.84, 19.05], [72.841, 19.051]]
  }]
}
```

Upload the exported JSON to the existing bucket:

- Bucket: `hawa-mode-team-twopointers-2026`
- Key: `graph/graph.json`

The notebook includes an optional `UPLOAD_TO_S3` flag, off by default. Enable it only after AWS credentials/role permissions have been configured. Never put access keys in the notebook.

## 6. Environment variables for the route Lambda

Set these in the Lambda configuration or SAM parameter values; do not set them in the frontend:

| Variable | Value |
|---|---|
| `AWS_REGION` | `ap-south-1` |
| `GRAPH_S3_BUCKET` | `hawa-mode-team-twopointers-2026` |
| `GRAPH_S3_KEY` | `graph/graph.json` |
| `SNAPSHOT_TABLE` | `HawaMode-EnvironmentalSnapshots` |
| `CORRIDOR_ID` | `BANDRA_GOREGAON` |
| `ANCHOR_IDS` | comma-separated anchor IDs, e.g. `A01,A02,A03,A04,A05,A06` |
| `ALLOWED_ORIGIN` | Sohana's actual Amplify origin; do not leave `*` for production |

The Lambda needs least-privilege permissions for `s3:GetObject` on the graph key, `dynamodb:Query` on the snapshot table, and CloudWatch Logs writes.

## 7. Rahul's DynamoDB ingestion contract

See [`contracts/rahul_data_contract.md`](contracts/rahul_data_contract.md). In brief:

- `PK = CORRIDOR#BANDRA_GOREGAON#ANCHOR#A01`
- `SK = FORECAST#<ISO8601 valid time>`
- `latitude`, `longitude`, `pm2_5`, `validTime`, `source` are required.
- `expiresAt` is a Number containing Unix epoch seconds.

The Lambda queries a bounded near-term forecast window for each configured anchor and selects the common `validTime` nearest to `departure_time` (or current India time if omitted). It ignores expired TTL items. Rahul should keep near-term forecast items in DynamoDB and historical archives in S3, and must use the same PK/SK convention and preserve provider/model-cell coordinates. If Rahul's implementation uses a different schema, update the contract and Lambda together before integration.

## 8. Sohana's frontend contract

See [`contracts/sohana_api_contract.md`](contracts/sohana_api_contract.md).

- Method/path: `POST /route/compare`.
- Input: `origin.lat/lon`, `destination.lat/lon`, `mode=drive`.
- React-Leaflet Polyline coordinates are supplied as `leaflet_positions` in `[latitude, longitude]` order; GeoJSON `geometry.coordinates` use `[longitude, latitude]`.
- Red is `fastest_route`; Green is `cleanest_route`.
- Display modelled PM2.5/exposure-index caveats and source timestamps.

## 9. AWS deployment

The repository includes `template.yaml` for AWS SAM. Before deployment:

1. Confirm the S3 graph JSON is uploaded.
2. Confirm Rahul has populated DynamoDB using the agreed schema.
3. Create/verify the Lambda execution role with least-privilege S3/DynamoDB/Logs access.
4. Install AWS CLI and AWS SAM CLI; configure credentials via an authorized AWS SSO/role profile (never commit credentials).
5. Build and deploy in `ap-south-1` using the SAM template parameters.

```powershell
sam build --template-file template.yaml
sam deploy --guided --region ap-south-1
```

For a manual ZIP package without SAM:

```powershell
python scripts/package_lambda.py --output build/hawa-mode-route-lambda.zip
```

If your machine already has NetworkX installed but is temporarily offline, use `--reuse-installed`. The Lambda Python runtime provides Boto3; local development installs it from `requirements.txt`.

Set Lambda handler to `backend.api.lambda_handler.lambda_handler`, runtime to Python 3.13, and the environment variables above. The Lambda is not deployed by this repository creation; deployment requires authorized AWS credentials and teammate data/graph outputs.

## 10. Important modelling caveats

- The route API selects the common forecast snapshot nearest to the requested departure time, then freezes it across all route edges. Time-dependent edge-arrival forecasts and the six-hour departure-window ranking are separate work with Shreya's module.
- Open-Meteo's CAMS global product is approximately 45 km and 3-hourly. Mumbai does not receive the 11 km CAMS Europe product. Confirm the actual `domains`/model metadata returned by the API.
- Road multipliers and class speeds are project heuristics, not measured emission factors or live traffic. With the specified speed assumptions, multiplier/speed ratios are nearly equal across classes; if base PM2.5 is spatially uniform, road class alone may not create a materially different Green path.
- Exposure index is `sum(PM2.5_edge × edge_duration_minutes)`, units µg·min/m³. It is not actual absorbed/inhaled dose or a medical safety score.
- A Green path may be identical to Red, or may not reduce the estimate on some OD pairs. Report observed output honestly.
- The synthetic assets are test fixtures only. Do not use them as real pollution observations in the hackathon pitch.

## 11. Documentation references

- [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api)
- [OSMnx User Reference](https://osmnx.readthedocs.io/en/stable/user-reference.html)
- [NetworkX A* shortest path](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.shortest_paths.astar.astar_path.html)
- [AWS Lambda Python](https://docs.aws.amazon.com/lambda/latest/dg/lambda-python.html)
- [AWS SAM](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/what-is-sam.html)
- [OpenStreetMap copyright and ODbL](https://www.openstreetmap.org/copyright)
