"""SQLite SnapshotStore: the local equivalent of the DynamoDB hot-snapshot table.

Justification: SQLite ships with Python (no server, no install), supports
concurrent readers (WAL) for the API threads + the ingestion thread, and keeps
upserts keyed by (corridor, anchor, valid_time_utc) like the DynamoDB PK/SK.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..config import CORRIDOR_ID
from .base import SnapshotStore

_SCHEMA = """
CREATE TABLE IF NOT EXISTS env_records (
    corridor_id     TEXT NOT NULL,
    anchor_id       TEXT NOT NULL,
    valid_time_utc  TEXT NOT NULL,
    valid_time      TEXT NOT NULL,
    retrieved_at    TEXT NOT NULL,
    quality_flag    TEXT NOT NULL,
    pm2_5_ug_m3     REAL,
    expires_at      INTEGER NOT NULL,
    record_json     TEXT NOT NULL,
    PRIMARY KEY (corridor_id, anchor_id, valid_time_utc)
);
CREATE INDEX IF NOT EXISTS idx_env_time ON env_records (corridor_id, valid_time_utc);
CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id      TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    status      TEXT NOT NULL,
    run_json    TEXT NOT NULL
);
"""


def _z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SQLiteSnapshotStore(SnapshotStore):
    def __init__(self, path: Path | str, corridor_id: str = CORRIDOR_ID):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.corridor_id = corridor_id
        with self._conn() as c:
            c.executescript(_SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=30)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def put_records(self, records: list[dict], retrieved_at: datetime, ttl_hours: float) -> dict:
        expires = int((retrieved_at + timedelta(hours=ttl_hours)).timestamp())
        rows = []
        for r in records:
            rows.append((r["corridor_id"], r["anchor_id"], r["valid_time_utc"], r["valid_time"], r["retrieved_at"],
                         r["quality_flag"], r["pm2_5_ug_m3"], expires, json.dumps(r, ensure_ascii=False)))
        # Upsert, but never let an OLDER retrieval overwrite a newer one for the same hour.
        sql = """INSERT INTO env_records VALUES (?,?,?,?,?,?,?,?,?)
                 ON CONFLICT(corridor_id, anchor_id, valid_time_utc) DO UPDATE SET
                   valid_time=excluded.valid_time, retrieved_at=excluded.retrieved_at,
                   quality_flag=excluded.quality_flag, pm2_5_ug_m3=excluded.pm2_5_ug_m3,
                   expires_at=excluded.expires_at, record_json=excluded.record_json
                 WHERE excluded.retrieved_at >= env_records.retrieved_at"""
        with self._conn() as c:
            c.executemany(sql, rows)
        return {"written": len(rows), "failed": 0}

    def _rows_to_records(self, rows, now: datetime) -> tuple[list[dict], int]:
        fresh, expired = [], 0
        now_s = int(now.timestamp())
        for expires_at, record_json in rows:
            if int(expires_at) <= now_s:
                expired += 1
                continue
            fresh.append(json.loads(record_json))
        return fresh, expired

    def query_window(self, anchor_id: str, start_utc: datetime, end_utc: datetime, now: datetime) -> dict:
        with self._conn() as c:
            rows = c.execute(
                "SELECT expires_at, record_json FROM env_records WHERE corridor_id=? AND anchor_id=? "
                "AND valid_time_utc BETWEEN ? AND ? ORDER BY valid_time_utc",
                (self.corridor_id, anchor_id, _z(start_utc), _z(end_utc))).fetchall()
        fresh, expired = self._rows_to_records(rows, now)
        return {"fresh": fresh, "expired_rejected": expired}

    def query_all(self, start_utc: datetime, end_utc: datetime, now: datetime) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT expires_at, record_json FROM env_records WHERE corridor_id=? "
                "AND valid_time_utc BETWEEN ? AND ? ORDER BY anchor_id, valid_time_utc",
                (self.corridor_id, _z(start_utc), _z(end_utc))).fetchall()
        return self._rows_to_records(rows, now)[0]

    def time_range(self) -> dict:
        with self._conn() as c:
            row = c.execute("SELECT MIN(valid_time_utc), MAX(valid_time_utc), COUNT(*), MAX(retrieved_at) "
                            "FROM env_records WHERE corridor_id=?", (self.corridor_id,)).fetchone()
        return {"min_valid_time_utc": row[0], "max_valid_time_utc": row[1], "records": row[2], "latest_retrieved_at": row[3]}

    def record_run(self, run: dict) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO ingestion_runs VALUES (?,?,?,?)",
                      (run["run_id"], run.get("created_at", _z(datetime.now(timezone.utc))), run.get("status", "unknown"),
                       json.dumps(run, ensure_ascii=False, default=str)))

    def latest_runs(self, limit: int = 5) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT run_json FROM ingestion_runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def describe(self) -> str:
        return f"sqlite:{self.path}"
