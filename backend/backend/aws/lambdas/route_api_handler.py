"""Minimal 3-route Lambda handler (kept for compatibility; the SAM template now deploys api_handler.py, the full API).

Replaces Tejaswee's `api/lambda_handler.py`, whose DynamoDB reader was verified to be
incompatible with Rahul's writer (reports/history/01_AUDIT_REPORT.md section 2.2). This handler
is a thin adapter over the same HawaService used locally, with
HAWA_STORAGE_BACKEND=aws (graph from S3, snapshot from DynamoDB).

Routes: POST /route/compare, GET /forecast/status, GET /benchmark.
"""
from __future__ import annotations

import base64
import json
import os
from typing import Any

from ...api.service import HawaService, ServiceError

_SERVICE: HawaService | None = None


def _service() -> HawaService:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = HawaService()
        _SERVICE.load_graph()
    return _SERVICE


def _response(status: int, body: Any) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json",
                    "access-control-allow-origin": os.getenv("ALLOWED_ORIGIN", "*"),
                    "access-control-allow-headers": "content-type,authorization",
                    "access-control-allow-methods": "GET,POST,OPTIONS"},
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }


def _body(event: dict) -> dict:
    raw = event.get("body")
    if raw is None:
        return {k: v for k, v in event.items() if k in ("origin", "destination", "departure_time", "mode",
                                                        "include_departure_windows", "include_segments")}
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    data = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(data, dict):
        raise ServiceError(400, "Request body must be a JSON object.")
    return data


def lambda_handler(event: dict, context: Any) -> dict:
    http = event.get("requestContext", {}).get("http", {})
    method = (http.get("method") or event.get("httpMethod") or "POST").upper()
    path = event.get("rawPath") or event.get("path") or "/route/compare"
    if method == "OPTIONS":
        return _response(204, {})
    try:
        svc = _service()
        if method == "POST" and path.endswith("/route/compare"):
            body = _body(event)
            if not isinstance(body.get("origin"), dict) or not isinstance(body.get("destination"), dict):
                raise ServiceError(400, "Request must include origin and destination objects (name or lat/lon).")
            return _response(200, svc.compare(body))
        if method == "GET" and path.endswith("/forecast/status"):
            return _response(200, svc.forecast_status())
        if method == "GET" and path.endswith("/benchmark"):
            res = svc.cached_benchmark()
            return _response(200, res) if res else _response(404, {"error": "No benchmark available."})
        return _response(404, {"error": f"No route for {method} {path}"})
    except ServiceError as exc:
        return _response(exc.status_code, exc.body())
    except json.JSONDecodeError:
        return _response(400, {"error": "Request body must be valid JSON."})
    except Exception:  # noqa: BLE001 - logged to CloudWatch, internals not exposed
        import logging
        logging.getLogger().exception("route_api_failed")
        return _response(500, {"error": "Route comparison failed. Check CloudWatch logs."})
