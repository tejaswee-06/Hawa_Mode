#!/usr/bin/env bash
# Runs EVERY remaining step in order on a machine with internet + AWS credentials. Stops at the first failure.
# Usage: AWS_PROFILE=<profile> ./scripts/run_remaining.sh [alarm-email]
set -euo pipefail
cd "$(dirname "$0")/.."
export HAWA_REGION="${HAWA_REGION:-ap-south-1}"
step() { echo; echo "=== $* ==="; }
step "1/7 install + unit tests";        pip install -q -r requirements-dev.txt && python -m pytest
step "2/7 verify Open-Meteo assumptions"; python scripts/verify_providers.py
step "3/7 extract Mumbai graph (Overpass)"; python -m backend.geospatial.extract_graph --out-dir data/graph
step "4/7 deploy stack";                ./scripts/deploy.sh "${1:-}"
ACCT=$(aws sts get-caller-identity --query Account --output text)
export HAWA_BUCKET="hawa-mode-${ACCT}-${HAWA_REGION}" HAWA_TABLE="hawa-mode-env-snapshots"
python - <<'PY'
import json, boto3, os
from backend.aws.s3_storage import S3Store, graph_key
store = S3Store(boto3.client("s3", region_name=os.environ["HAWA_REGION"]), os.environ["HAWA_BUCKET"])
ver = json.load(open("data/graph/graph_meta.json"))["graph_version"]
for f in ("graph.graphml", "graph.json", "graph_meta.json"):
    store.upload_file(f"data/graph/{f}", graph_key(ver, f))
print("uploaded graphs/%s/" % ver)
PY
step "6/7 live smoke test";             python scripts/smoke_live.py
step "7/7 live pytest";                 HAWA_LIVE_AWS=1 python -m pytest backend/tests/test_live_aws.py -v
echo; echo "ALL STEPS PASSED. Graph version: $(python -c "import json;print(json.load(open('data/graph/graph_meta.json'))['graph_version'])")"
echo "Now: commit data/graph/*, send graph_version to Tejaswee, screenshot AWS console (see docs/AWS_DEPLOYMENT.md)."
