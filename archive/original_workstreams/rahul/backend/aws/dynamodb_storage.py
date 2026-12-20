"""DynamoDB hot cache. TTL deletion is asynchronous => readers MUST check expiresAt themselves."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError

from ..config import CORRIDOR_ID
from ..logging_utils import get_logger, log_event

log = get_logger("hawa.dynamodb")


def pk_for(anchor_id: str, corridor_id: str = CORRIDOR_ID) -> str:
    return f"CORRIDOR#{corridor_id}#ANCHOR#{anchor_id}"


def sk_for(valid_time_iso: str) -> str:
    # Local ISO-8601 with fixed +05:30 offset sorts lexicographically == chronologically.
    return f"FORECAST#{valid_time_iso}"


def _to_decimal(obj: Any) -> Any:
    return json.loads(json.dumps(obj), parse_float=Decimal)


def _from_decimal(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    if isinstance(obj, dict):
        return {k: _from_decimal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_decimal(v) for v in obj]
    return obj


def record_to_item(rec: dict, retrieved_at: datetime, ttl_hours: float) -> dict:
    expires = int((retrieved_at + timedelta(hours=ttl_hours)).timestamp())
    return _to_decimal({
        "PK": pk_for(rec["anchor_id"], rec["corridor_id"]),
        "SK": sk_for(rec["valid_time"]),
        "pm25": rec["pm2_5_ug_m3"],            # None -> DynamoDB NULL (never 0)
        "weather": rec["weather"],
        "source": rec["source"],
        "retrievedAt": rec["retrieved_at"],
        "expiresAt": expires,                  # Number, epoch seconds => TTL attribute
        "qualityFlag": rec["quality_flag"],
        "flags": rec["flags"],
        "validTimeUtc": rec["valid_time_utc"],
        "modelDomain": rec["model_domain"],
        "modelResolution": rec["model_resolution"],
    })


def is_expired(item: dict, now: datetime) -> bool:
    """Application-level expiry check (independent of DynamoDB's lazy TTL sweeper)."""
    exp = item.get("expiresAt")
    if exp is None:
        return True  # no expiry attribute => cannot be trusted as fresh
    return int(exp) <= int(now.timestamp())


class DynamoStore:
    def __init__(self, table):
        self.table = table

    def put_records(self, records: list[dict], retrieved_at: datetime, ttl_hours: float) -> dict:
        """Returns {'written': n, 'failed': n}. Falls back to per-item puts if a batch fails."""
        items = [record_to_item(r, retrieved_at, ttl_hours) for r in records]
        written = failed = 0
        for i in range(0, len(items), 25):
            chunk = items[i:i + 25]
            try:
                with self.table.batch_writer(overwrite_by_pkeys=["PK", "SK"]) as bw:
                    for it in chunk:
                        bw.put_item(Item=it)
                written += len(chunk)
            except ClientError as exc:
                log_event(log, "batch_write_failed_falling_back", logging.WARNING, error=str(exc))
                for it in chunk:
                    try:
                        self.table.put_item(Item=it)
                        written += 1
                    except ClientError as exc2:
                        failed += 1
                        log_event(log, "put_item_failed", logging.ERROR, pk=it["PK"], sk=it["SK"], error=str(exc2))
        return {"written": written, "failed": failed}

    def get_record(self, anchor_id: str, valid_time_iso: str, now: datetime) -> tuple[dict | None, str]:
        """Status: 'fresh' | 'expired' (present but past expiresAt) | 'absent'."""
        resp = self.table.get_item(Key={"PK": pk_for(anchor_id), "SK": sk_for(valid_time_iso)})
        item = resp.get("Item")
        if not item:
            return None, "absent"
        item = _from_decimal(item)
        if is_expired(item, now):
            return None, "expired"
        return item, "fresh"

    def query_window(self, anchor_id: str, start_iso: str, end_iso: str, now: datetime) -> dict:
        """Items with start <= valid_time <= end. Expired-but-present items are rejected and counted."""
        from boto3.dynamodb.conditions import Key
        resp = self.table.query(KeyConditionExpression=Key("PK").eq(pk_for(anchor_id)) &
                                Key("SK").between(sk_for(start_iso), sk_for(end_iso)))
        fresh, expired = [], 0
        for raw in resp.get("Items", []):
            item = _from_decimal(raw)
            if is_expired(item, now):
                expired += 1
            else:
                fresh.append(item)
        return {"fresh": fresh, "expired_rejected": expired}
