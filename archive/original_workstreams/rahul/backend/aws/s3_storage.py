"""S3 helpers: raw / curated / graphs / benchmarks / models prefixes with deterministic keys."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from botocore.exceptions import ClientError

PREFIXES = ("raw", "curated", "graphs", "benchmarks", "models")


def hour_partition(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return f"dt={dt:%Y-%m-%d}/hour={dt:%H}"


def raw_key(kind: str, retrieved_at: datetime) -> str:
    """One immutable object per provider per UTC hour => duplicate invocations are detected."""
    return f"raw/{kind}/{hour_partition(retrieved_at)}/{kind}.json"


def manifest_key(retrieved_at: datetime) -> str:
    return f"raw/manifests/{hour_partition(retrieved_at)}/manifest.json"


def curated_key(retrieved_at: datetime) -> str:
    return f"curated/{hour_partition(retrieved_at)}/snapshot.jsonl"


CURATED_LATEST_KEY = "curated/latest.json"


def graph_key(graph_version: str, filename: str) -> str:
    return f"graphs/{graph_version}/{filename}"


class S3Store:
    def __init__(self, client, bucket: str):
        self.client, self.bucket = client, bucket

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def put_json(self, key: str, obj: Any) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=json.dumps(obj, separators=(",", ":")).encode(),
                               ContentType="application/json", ServerSideEncryption="AES256")

    def get_json(self, key: str) -> Any:
        return json.loads(self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read())

    def put_jsonl(self, key: str, rows: list[dict]) -> None:
        body = "\n".join(json.dumps(r, separators=(",", ":")) for r in rows).encode()
        self.client.put_object(Bucket=self.bucket, Key=key, Body=body, ContentType="application/x-ndjson",
                               ServerSideEncryption="AES256")

    def get_jsonl(self, key: str) -> list[dict]:
        body = self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read().decode()
        return [json.loads(line) for line in body.splitlines() if line.strip()]

    def upload_file(self, path: str, key: str, content_type: str = "application/octet-stream") -> None:
        self.client.upload_file(path, self.bucket, key, ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "AES256"})
