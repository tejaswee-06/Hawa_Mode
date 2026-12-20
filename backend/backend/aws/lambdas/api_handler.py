"""AWS Lambda entry point for the whole Hawa Mode API (API Gateway HTTP API -> Mangum -> FastAPI).

The deployed API is the SAME FastAPI app as the local server (backend.api.app), so the contract
is identical: POST /route/compare, GET /forecast/status, GET /benchmark, /locations, /health,
/advisory/*, /voice/* ... With HAWA_STORAGE_BACKEND=aws the road graph is downloaded once per
container from s3://$HAWA_BUCKET/$HAWA_GRAPH_S3_KEY and snapshots are read from DynamoDB.

The lean bundle has no pandas/scikit-learn, so the CPCB station-forecast endpoints answer 503
with an explanation; routing, departure windows and the advisory do not depend on them.
"""
from __future__ import annotations

from mangum import Mangum

from ...api.app import create_app, get_service

# No background ingestion thread in Lambda: EventBridge Scheduler runs the collector instead.
_app = create_app(start_background=False)
get_service().load_graph()  # cold start: graph from S3 into /tmp, reused by warm invocations

handler = Mangum(_app, lifespan="off", api_gateway_base_path=None)
