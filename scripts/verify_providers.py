"""Run ONCE on a machine with internet. Verifies live Open-Meteo assumptions that cannot be checked offline:
 - air-quality request with domains=cams_global, timezone=Asia/Kolkata, past/forecast days is accepted
 - multi-coordinate requests return a JSON list in request order
 - pm2_5 unit string, utc_offset_seconds == 19800, resolved lat/lon (do all anchors share one model cell?)
 - weather variables are all present; normalization succeeds
Exit code 0 = live provider contract OK.  Source: Rahul's scripts/verify_providers.py.
"""
import sys
from datetime import datetime, timezone

import _bootstrap  # noqa: F401
from backend.config import ANCHORS, get_settings
from backend.ingestion.normalizer import normalize_location
from backend.ingestion.open_meteo_client import fetch_and_validate

s = get_settings()
ok = True
out = {}
for kind in ("air_quality", "weather"):
    try:
        res, params = fetch_and_validate(kind, ANCHORS, s)
        out[kind] = res
        print(f"PASS {kind}: {len(res.payload)} locations, HTTP {res.status}, attempts={res.attempts}\n     {res.url}")
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"FAIL {kind}: {type(exc).__name__}: {exc}")
if "air_quality" in out:
    locs = out["air_quality"].payload
    cells = {(loc["latitude"], loc["longitude"]) for loc in locs}
    print(f"INFO pm2_5 unit={locs[0]['hourly_units']['pm2_5']!r}; hours={len(locs[0]['hourly']['time'])}; "
          f"distinct resolved cells among {len(locs)} anchors: {len(cells)} {sorted(cells)}")
    now = datetime.now(timezone.utc)
    w = out.get("weather")
    try:
        recs = normalize_location({"anchor_id": "A01", "lat": ANCHORS[0].lat, "lon": ANCHORS[0].lon}, locs[0],
                                  w.payload[0] if w else None, now, now, s.stale_after_hours)
        flags = sorted({r["quality_flag"] for r in recs})
        missing = sum(r["pm2_5_ug_m3"] is None for r in recs)
        print(f"PASS normalize: {len(recs)} hourly records, quality flags={flags}, null PM2.5 hours={missing}")
        print(f"INFO first record valid_time={recs[0]['valid_time']} last={recs[-1]['valid_time']}")
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"FAIL normalize: {type(exc).__name__}: {exc}")
sys.exit(0 if ok else 1)
