"""Optional CloudWatch custom metrics for benchmark/advisory observability. No-op unless explicitly enabled.
Nothing here claims a deployed dashboard: it only emits metrics if credentials + permission exist."""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("hawa.cloudwatch")


def publish_metrics(namespace: str, region: str, metrics: dict[str, tuple[float, str]], dimensions: dict[str, str] | None = None, client: Any | None = None) -> dict:
    """metrics: name -> (value, unit). Returns {'published': bool, 'reason': str}."""
    data = [
        {"MetricName": k, "Value": float(v), "Unit": u, "Dimensions": [{"Name": dk, "Value": dv} for dk, dv in (dimensions or {}).items()]}
        for k, (v, u) in metrics.items() if v is not None
    ]
    if not data:
        return {"published": False, "reason": "no metric values"}
    try:
        if client is None:
            import boto3
            client = boto3.client("cloudwatch", region_name=region)
        client.put_metric_data(Namespace=namespace, MetricData=data)
        return {"published": True, "reason": f"{len(data)} metrics to {namespace}"}
    except Exception as exc:
        log.warning("cloudwatch publish failed: %s", type(exc).__name__)
        return {"published": False, "reason": type(exc).__name__}


def benchmark_metrics(summary: dict) -> dict[str, tuple[float, str]]:
    prov = summary.get("provenance", {}).get("data_kind", "unspecified")
    return {
        "BenchmarkMeanExposureImprovementPct": (summary["exposure_improvement_pct"].get("mean"), "Percent"),
        "BenchmarkLowerExposureSharePct": (summary["outcome_shares_pct"].get("lower_exposure"), "Percent"),
        "BenchmarkLatencyP50Ms": (summary["latency_ms"].get("p50"), "Milliseconds"),
        "BenchmarkLatencyP95Ms": (summary["latency_ms"].get("p95"), "Milliseconds"),
        "BenchmarkFailureRatePct": (summary["rates"]["failure_rate_pct"], "Percent"),
        "BenchmarkMissingDataRatePct": (summary["rates"]["missing_data_rate_pct"], "Percent"),
    }
