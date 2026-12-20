"""AWS Lambda handler for POST /route/compare (API Gateway HTTP API v2)."""
from __future__ import annotations

import base64
import json
import logging
import os
import time
from decimal import Decimal
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import boto3
from boto3.dynamodb.conditions import Key
import networkx as nx

from backend.geospatial.graph_loader import load_graph_json
from backend.routing.route_service import compare_routes, RouteInputError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_GRAPH_CACHE: nx.MultiDiGraph | None = None


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    allowed_origin = os.getenv("ALLOWED_ORIGIN", "*")
    return {
        "statusCode": status_code,
        "headers": {
            "content-type": "application/json",
            "access-control-allow-origin": allowed_origin,
            "access-control-allow-headers": "content-type,authorization",
            "access-control-allow-methods": "POST,OPTIONS",
        },
        "body": json.dumps(body, default=_json_default, ensure_ascii=False),
    }


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    body = event.get("body")
    if body is None:
        # Also permit direct invocation with the request object itself.
        body = event
    elif event.get("isBase64Encoded"):
        try:
            body = base64.b64decode(body).decode("utf-8")
        except Exception as exc:
            raise RouteInputError("Request body is not valid base64 JSON.") from exc
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RouteInputError("Request body must be valid JSON.") from exc
    if not isinstance(body, dict):
        raise RouteInputError("Request body must be a JSON object.")
    return body


def _load_graph() -> nx.MultiDiGraph:
    global _GRAPH_CACHE
    if _GRAPH_CACHE is not None:
        return _GRAPH_CACHE
    bucket = os.getenv("GRAPH_S3_BUCKET")
    key = os.getenv("GRAPH_S3_KEY", "graph/graph.json")
    region = os.getenv("AWS_REGION", "ap-south-1")
    if not bucket:
        raise RuntimeError("GRAPH_S3_BUCKET environment variable is not configured.")
    s3 = boto3.client("s3", region_name=region)
    response = s3.get_object(Bucket=bucket, Key=key)
    payload = json.loads(response["Body"].read().decode("utf-8"))
    # Reuse the same strict schema validator without requiring a local file.
    import tempfile
    from pathlib import Path
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as handle:
        json.dump(payload, handle)
        temporary_path = Path(handle.name)
    try:
        _GRAPH_CACHE = load_graph_json(temporary_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    logger.info("Loaded road graph from s3://%s/%s: nodes=%d edges=%d", bucket, key, _GRAPH_CACHE.number_of_nodes(), _GRAPH_CACHE.number_of_edges())
    return _GRAPH_CACHE


def _latest_samples(requested_time: str | None = None) -> list[dict[str, Any]]:
    """Fetch the newest common forecast timestamp across all configured anchors.

    Querying one latest item per anchor can mix timestamps if ingestion is only
    partially complete. We fetch a bounded recent window per anchor and select
    the latest validTime present for every anchor.
    """
    table_name = os.getenv("SNAPSHOT_TABLE", "HawaMode-EnvironmentalSnapshots")
    corridor_id = os.getenv("CORRIDOR_ID", "BANDRA_GOREGAON")
    anchor_ids = [item.strip() for item in os.getenv("ANCHOR_IDS", "A01,A02,A03,A04,A05,A06").split(",") if item.strip()]
    if not anchor_ids:
        raise RuntimeError("ANCHOR_IDS must contain at least one anchor identifier.")

    dynamodb = boto3.resource("dynamodb", region_name=os.getenv("AWS_REGION", "ap-south-1"))
    table = dynamodb.Table(table_name)
    records_by_anchor: dict[str, dict[str, dict[str, Any]]] = {}
    now_epoch = time.time()
    if requested_time:
        try:
            target_time = datetime.fromisoformat(requested_time.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise RouteInputError("departure_time must be a valid ISO 8601 timestamp string.") from exc
        if target_time.tzinfo is None:
            target_time = target_time.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
    else:
        target_time = datetime.now(ZoneInfo("Asia/Kolkata"))
    target_time = target_time.astimezone(timezone.utc)

    for anchor_id in anchor_ids:
        partition_key = f"CORRIDOR#{corridor_id}#ANCHOR#{anchor_id}"
        result = table.query(
            KeyConditionExpression=Key("PK").eq(partition_key) & Key("SK").begins_with("FORECAST#"),
            # The hot table keeps a bounded near-term forecast window. Ascending
            # order ensures the earliest forecast hours (near now) are returned.
            ScanIndexForward=True,
            Limit=48,
        )
        by_time: dict[str, dict[str, Any]] = {}
        for item in result.get("Items", []):
            try:
                lat = float(item["latitude"])
                lon = float(item["longitude"])
                pm25 = float(item.get("pm2_5", item.get("pm25")))
                valid_time = str(item.get("validTime", item.get("valid_time", "")))
                if not valid_time:
                    continue
                expires_at = item.get("expiresAt")
                if expires_at is not None and float(expires_at) <= now_epoch:
                    continue
                if not (-90 <= lat <= 90 and -180 <= lon <= 180) or pm25 < 0:
                    continue
            except (KeyError, TypeError, ValueError):
                logger.warning("Skipping malformed environmental item for anchor %s", anchor_id)
                continue
            by_time[valid_time] = {
                "anchor_id": anchor_id,
                "latitude": lat,
                "longitude": lon,
                "pm2_5": pm25,
                "valid_time": valid_time,
                "source": str(item.get("source", "open-meteo-cams")),
                "model_resolution_km": float(item["modelResolutionKm"]) if item.get("modelResolutionKm") is not None else None,
                "temporal_resolution_hours": float(item["temporalResolutionHours"]) if item.get("temporalResolutionHours") is not None else None,
            }
        records_by_anchor[anchor_id] = by_time

    if any(not records for records in records_by_anchor.values()):
        missing = [anchor for anchor, records in records_by_anchor.items() if not records]
        raise RuntimeError(f"No fresh valid environmental records found for anchors: {', '.join(missing)}")

    common_times = set.intersection(*(set(records) for records in records_by_anchor.values()))
    if not common_times:
        raise RuntimeError("No common validTime exists across configured anchors; check Rahul's ingestion timing/schema.")
    # Select the common forecast timestamp nearest to the requested departure.
    # Prefer a future timestamp on an exact-distance tie.
    def time_distance(valid_time: str) -> tuple[float, bool]:
        try:
            parsed = datetime.fromisoformat(valid_time.replace("Z", "+00:00"))
        except ValueError as exc:
            raise RuntimeError(f"Invalid validTime in DynamoDB: {valid_time}") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
        parsed = parsed.astimezone(timezone.utc)
        delta = (parsed - target_time).total_seconds()
        return abs(delta), delta < 0

    selected_time = min(common_times, key=time_distance)
    samples = [records_by_anchor[anchor_id][selected_time] for anchor_id in anchor_ids]
    logger.info("Using environmental snapshot valid_time=%s anchor_count=%d", selected_time, len(samples))
    return samples


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Handle API Gateway HTTP API v2 event or direct Lambda test event."""
    method = (event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod") or "POST").upper()
    if method == "OPTIONS":
        return _response(204, {})
    if method != "POST":
        return _response(405, {"error": "Method not allowed. Use POST /route/compare."})

    try:
        body = _parse_body(event)
        if body.get("mode", "drive") != "drive":
            raise RouteInputError("Only mode='drive' is supported by this MVP.")
        origin = body.get("origin")
        destination = body.get("destination")
        if not isinstance(origin, dict) or not isinstance(destination, dict):
            raise RouteInputError("Request must include origin and destination objects with lat/lon.")
        graph = _load_graph()
        samples = _latest_samples(body.get("departure_time"))
        result = compare_routes(graph, origin, destination, samples)
        logger.info(
            "route_compare_success origin_node=%s destination_node=%s fast_nodes=%s clean_nodes=%s",
            result["origin_node"], result["destination_node"],
            result["fastest_route"]["nodes_expanded"], result["cleanest_route"]["nodes_expanded"],
        )
        return _response(200, result)
    except RouteInputError as exc:
        return _response(400, {"error": str(exc)})
    except nx.NetworkXNoPath as exc:
        return _response(422, {"error": "No directed drive route exists for these endpoints.", "detail": str(exc)})
    except Exception as exc:  # logged for CloudWatch; do not expose internals to API caller
        logger.exception("route_compare_failed")
        return _response(500, {"error": "Route comparison failed. Check Lambda CloudWatch logs."})
