"""S3 ObjectStore (AWS deployment; not required for local operation).

Source: Rahul's aws/s3_storage.py, now implementing the common ObjectStore interface.
"""
from __future__ import annotations

import json
from typing import Any

from botocore.exceptions import ClientError

from ..storage.base import ObjectStore
from ..storage.keys import CURATED_LATEST_KEY, curated_key, graph_key, hour_partition, manifest_key, raw_key  # noqa: F401


class S3Store(ObjectStore):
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

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            keys += [o["Key"] for o in page.get("Contents", [])]
        return sorted(keys)

    def upload_file(self, path: str, key: str, content_type: str = "application/octet-stream") -> None:
        self.client.upload_file(path, self.bucket, key, ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "AES256"})

    def download_file(self, key: str, path: str) -> None:
        self.client.download_file(self.bucket, key, path)

    def describe(self) -> str:
        return f"s3://{self.bucket}"
