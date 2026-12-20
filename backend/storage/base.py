"""Storage interfaces. Local (filesystem + SQLite) and AWS (S3 + DynamoDB) implement the same API,
so the collector, normalizer, route service and API are storage-agnostic."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any


class ObjectStore(ABC):
    """Immutable raw provider payloads and curated snapshots (local dir or S3 bucket)."""

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def put_json(self, key: str, obj: Any) -> None: ...

    @abstractmethod
    def get_json(self, key: str) -> Any: ...

    @abstractmethod
    def put_jsonl(self, key: str, rows: list[dict]) -> None: ...

    @abstractmethod
    def get_jsonl(self, key: str) -> list[dict]: ...

    @abstractmethod
    def list_keys(self, prefix: str) -> list[str]: ...

    @abstractmethod
    def describe(self) -> str: ...


class SnapshotStore(ABC):
    """Latest environmental snapshot ("hot cache"): SQLite locally, DynamoDB on AWS.

    Expiry is ALWAYS checked by the reader (DynamoDB TTL deletion is asynchronous).
    """

    @abstractmethod
    def put_records(self, records: list[dict], retrieved_at: datetime, ttl_hours: float) -> dict: ...

    @abstractmethod
    def query_window(self, anchor_id: str, start_utc: datetime, end_utc: datetime, now: datetime) -> dict:
        """Return {'fresh': [canonical records], 'expired_rejected': int} for start <= valid_time <= end."""

    @abstractmethod
    def query_all(self, start_utc: datetime, end_utc: datetime, now: datetime) -> list[dict]: ...

    @abstractmethod
    def record_run(self, run: dict) -> None: ...

    @abstractmethod
    def latest_runs(self, limit: int = 5) -> list[dict]: ...

    @abstractmethod
    def describe(self) -> str: ...
