"""Local storage adapters (filesystem + SQLite) and the canonical record contract."""
from datetime import datetime, timedelta, timezone

import pytest

from backend.contracts.schemas import LOW_SPATIAL_RESOLUTION, RECORD_FIELDS, validate_record
from backend.ingestion.normalizer import normalize_location
from backend.storage.keys import curated_key, manifest_key, raw_key
from backend.storage.local_fs import LocalObjectStore
from backend.storage.sqlite_store import SQLiteSnapshotStore

NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)


def test_local_object_store_roundtrip(tmp_path):
    st = LocalObjectStore(tmp_path)
    st.put_json("raw/a/x.json", {"μ": "µg/m³"})
    st.put_jsonl("curated/y.jsonl", [{"a": 1}, {"b": 2}])
    assert st.get_json("raw/a/x.json") == {"μ": "µg/m³"} and st.get_jsonl("curated/y.jsonl") == [{"a": 1}, {"b": 2}]
    assert st.exists("raw/a/x.json") and not st.exists("raw/none.json")
    assert st.list_keys("curated/") == ["curated/y.jsonl"]
    with pytest.raises(ValueError):
        st.put_json("../escape.json", {})


def test_keys_are_hour_partitioned():
    assert raw_key("air_quality", NOW) == "raw/air_quality/dt=2026-12-20/hour=02/air_quality.json"
    assert manifest_key(NOW).startswith("raw/manifests/") and curated_key(NOW).endswith("snapshot.jsonl")


def _records(aq, w):
    from backend.config import ANCHORS
    out = []
    for i, a in enumerate(ANCHORS):
        out += normalize_location({"anchor_id": a.anchor_id, "lat": a.lat, "lon": a.lon}, aq[i], w[i], NOW, NOW, 6)
    return out


def test_normalized_records_match_canonical_contract(aq_payload, weather_payload):
    aq_payload[1]["hourly"]["pm2_5"][3] = None
    aq_payload[1]["hourly"]["pm2_5"][4] = -2
    recs = _records(aq_payload, weather_payload)
    assert all(not validate_record(r) for r in recs)
    assert all(set(RECORD_FIELDS) <= set(r) and LOW_SPATIAL_RESOLUTION in r["quality_flags"] for r in recs)
    a02 = [r for r in recs if r["anchor_id"] == "A02"]
    assert a02[3]["pm2_5_ug_m3"] is None and a02[3]["quality_flag"] == "missing"
    assert a02[4]["pm2_5_ug_m3"] is None and a02[4]["quality_flag"] == "invalid"
    assert recs[0]["valid_time"].endswith("+05:30") and recs[0]["valid_time_utc"].endswith("Z")
    assert recs[0]["weather"]["temperature_2m"]["unit"] is not None


def test_sqlite_snapshot_store_window_expiry_and_newer_wins(tmp_path, aq_payload, weather_payload):
    st = SQLiteSnapshotStore(tmp_path / "s.sqlite3")
    recs = _records(aq_payload, weather_payload)
    assert st.put_records(recs, NOW, ttl_hours=6) == {"written": len(recs), "failed": 0}
    start, end = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc), datetime(2026, 12, 20, 7, 30, tzinfo=timezone.utc)
    win = st.query_window("A03", start, end, NOW + timedelta(hours=1))
    assert len(win["fresh"]) == 6 and win["expired_rejected"] == 0
    win = st.query_window("A03", start, end, NOW + timedelta(hours=7))          # present but logically expired
    assert win["fresh"] == [] and win["expired_rejected"] == 6
    # an OLDER retrieval must not overwrite a newer one
    older = [dict(r, retrieved_at="2026-12-19T00:00:00Z", pm2_5_ug_m3=999.0) for r in recs]
    st.put_records(older, NOW - timedelta(days=1), ttl_hours=200)
    again = st.query_all(start, end, NOW)
    assert all(r["pm2_5_ug_m3"] != 999.0 for r in again)
    st.record_run({"run_id": "r1", "created_at": "2026-12-20T02:30:00Z", "status": "ok"})
    assert st.latest_runs(1)[0]["run_id"] == "r1"
    assert st.time_range()["records"] == len(recs)
