"""Buffered CloudWatch custom metrics. Metric failures never break ingestion.

Source: Rahul's aws/cloudwatch_metrics.py. `LocalMetrics` is the local equivalent
(counts kept in memory and written into the ingestion run summary).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..logging_utils import get_logger, log_event

log = get_logger("hawa.metrics")

# Metric names (alarms/dashboard in infrastructure/template.yaml use these exact names)
COLLECTOR_INVOCATIONS = "CollectorInvocations"
INGESTION_SUCCESS = "IngestionSuccess"
INGESTION_FAILURE = "IngestionFailure"
API_RESPONSE_FAILURES = "ApiResponseFailures"
MISSING_ENV_FIELDS = "MissingEnvFields"
STALE_DATA = "StaleDataRecords"
NORMALIZATION_FAILURES = "NormalizationFailures"
DYNAMODB_FAILURES = "DynamoDbWriteFailures"
RECORDS_WRITTEN = "RecordsWritten"
DUPLICATE_SKIPPED = "DuplicateIngestionSkipped"


class MetricsEmitter:
    def __init__(self, client, namespace: str, enabled: bool = True, dimensions: dict | None = None):
        self.client, self.namespace, self.enabled = client, namespace, enabled
        self.dimensions = [{"Name": k, "Value": v} for k, v in (dimensions or {}).items()]
        self._buf: list[dict] = []

    def add(self, name: str, value: float = 1, unit: str = "Count") -> None:
        self._buf.append({"MetricName": name, "Value": float(value), "Unit": unit,
                          "Timestamp": datetime.now(timezone.utc), "Dimensions": self.dimensions})

    def flush(self) -> bool:
        if not self.enabled or not self._buf:
            self._buf = []
            return True
        ok = True
        for i in range(0, len(self._buf), 1000):
            try:
                self.client.put_metric_data(Namespace=self.namespace, MetricData=self._buf[i:i + 1000])
            except Exception as exc:  # noqa: BLE001 - metrics must never fail the pipeline
                ok = False
                log_event(log, "metric_flush_failed", logging.WARNING, error=str(exc))
        self._buf = []
        return ok


class LocalMetrics(MetricsEmitter):
    """Local stand-in: aggregates counters in memory; never calls AWS."""

    def __init__(self):
        super().__init__(client=None, namespace="local", enabled=False)
        self.counts: dict[str, float] = {}

    def add(self, name: str, value: float = 1, unit: str = "Count") -> None:
        self.counts[name] = self.counts.get(name, 0) + float(value)

    def flush(self) -> bool:
        return True
