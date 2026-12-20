"""DynamoDB SnapshotStore (AWS deployment; not required for local operation).

Source: Rahul's aws/dynamodb_storage.py. Changes made during integration:
  * implements the common SnapshotStore interface;
  * items now also carry `anchorId`, `latitude`, `longitude`, `validTime`, `pm2_5`
    and the full canonical record (`record`), which fixes the verified contract
    break where Tejaswee's route reader rejected every item (audit section 2.2);
  * readers check `expiresAt` themselves (TTL deletion is asynchronous).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError

from ..config import ANCHORS, CORRIDOR_ID, IST_OFFSET_SECONDS
from ..logging_utils import get_logger, log_event
from ..storage.base import SnapshotStore

log = get_logger("hawa.dynamodb")
IST = timezone(timedelta(seconds=IST_OFFSET_SECONDS))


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
        "anchorId": rec["anchor_id"],
        "latitude": rec["latitude"],
        "longitude": rec["longitude"],
        "validTime": rec["valid_time"],
        "validTimeUtc": rec["valid_time_utc"],
        "pm25": rec["pm2_5_ug_m3"],             # None -> DynamoDB NULL (never 0)
        "pm2_5": rec["pm2_5_ug_m3"],
        "weather": rec["weather"],
        "source": rec["source"],
        "retrievedAt": rec["retrieved_at"],
        "expiresAt": expires,                   # Number, epoch seconds => TTL attribute
        "qualityFlag": rec["quality_flag"],
        "qualityFlags": rec["quality_flags"],
        "modelDomain": rec["model_domain"],
        "modelResolution": rec["resolution"],
        "record": json.dumps(rec, separators=(",", ":")),
    })


def is_expired(item: dict, now: datetime) -> bool:
    exp = item.get("expiresAt")
    if exp is None:
        return True  # no expiry attribute => cannot be trusted as fresh
    return int(exp) <= int(now.timestamp())


def item_to_record(item: dict) -> dict:
    return json.loads(item["record"]) if "record" in item else item


class DynamoStore(SnapshotStore):
    def __init__(self, table, anchors=ANCHORS):
        self.table = table
        self.anchors = anchors

    def put_records(self, records: list[dict], retrieved_at: datetime, ttl_hours: float) -> dict:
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
        resp = self.table.get_item(Key={"PK": pk_for(anchor_id), "SK": sk_for(valid_time_iso)})
        item = resp.get("Item")
        if not item:
            return None, "absent"
        item = _from_decimal(item)
        if is_expired(item, now):
            return None, "expired"
        return item_to_record(item), "fresh"

    def query_window(self, anchor_id: str, start_utc: datetime, end_utc: datetime, now: datetime) -> dict:
        from boto3.dynamodb.conditions import Key
        start_iso = start_utc.astimezone(IST).isoformat()
        end_iso = end_utc.astimezone(IST).isoformat()
        kwargs = {"KeyConditionExpression": Key("PK").eq(pk_for(anchor_id)) &
                  Key("SK").between(sk_for(start_iso), sk_for(end_iso))}
        fresh, expired = [], 0
        while True:
            resp = self.table.query(**kwargs)
            for raw in resp.get("Items", []):
                item = _from_decimal(raw)
                if is_expired(item, now):
                    expired += 1
                else:
                    fresh.append(item_to_record(item))
            if "LastEvaluatedKey" not in resp:
                break
            kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
        return {"fresh": fresh, "expired_rejected": expired}

    def query_all(self, start_utc: datetime, end_utc: datetime, now: datetime) -> list[dict]:
        out: list[dict] = []
        for a in self.anchors:
            out += self.query_window(a.anchor_id, start_utc, end_utc, now)["fresh"]
        return out

    def record_run(self, run: dict) -> None:
        self.table.put_item(Item=_to_decimal({"PK": f"INGESTION#{CORRIDOR_ID}", "SK": f"RUN#{run.get('created_at')}#{run['run_id']}",
                                              "run": json.dumps(run, default=str),
                                              "expiresAt": int(datetime.now(timezone.utc).timestamp()) + 7 * 86400}))

    def latest_runs(self, limit: int = 5) -> list[dict]:
        from boto3.dynamodb.conditions import Key
        resp = self.table.query(KeyConditionExpression=Key("PK").eq(f"INGESTION#{CORRIDOR_ID}"),
                                ScanIndexForward=False, Limit=limit)
        return [json.loads(i["run"]) for i in resp.get("Items", [])]

    def describe(self) -> str:
        return f"dynamodb:{getattr(self.table, 'name', '?')}"
