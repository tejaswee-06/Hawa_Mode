"""Run ONCE on a machine with internet, before deploying. Verifies the assumptions that could not be checked offline:
 - air-quality request with domains=cams_global, timezone, past/forecast days is accepted
 - multi-coordinate requests return a JSON list in request order
 - pm2_5 unit string, utc_offset_seconds == 19800, resolved lat/lon (do all anchors share one model cell?)
 - weather variables are all present
Exit code 0 = safe to deploy."""
import sys

from backend.config import ANCHORS, get_settings
from backend.ingestion.normalizer import normalize_location
from backend.ingestion.open_meteo_client import fetch_and_validate
from datetime import datetime, timezone

s = get_settings()
ok = True
out = {}
for kind in ("air_quality", "weather"):
    try:
        res, params = fetch_and_validate(kind, ANCHORS, s)
        out[kind] = res
        print(f"PASS {kind}: {len(res.payload)} locations, attempts={res.attempts}\n     {res.url}")
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"FAIL {kind}: {type(exc).__name__}: {exc}")
if "air_quality" in out:
    locs = out["air_quality"].payload
    cells = {(l["latitude"], l["longitude"]) for l in locs}
    print(f"INFO pm2_5 unit={locs[0]['hourly_units']['pm2_5']!r}; distinct resolved cells among {len(locs)} anchors: {len(cells)}", sorted(cells))
    if len(cells) == 1:
        print("INFO all anchors share ONE model cell -> PM2.5 background is spatially uniform; keep the caveat in the UI.")
    now = datetime.now(timezone.utc)
    w = out.get("weather")
    try:
        recs = normalize_location({"anchor_id": "A01", "lat": ANCHORS[0].lat, "lon": ANCHORS[0].lon}, locs[0],
                                  w.payload[0] if w else None, now, now, s.stale_after_hours)
        flags = {r["quality_flag"] for r in recs}
        missing = sum(r["pm2_5_ug_m3"] is None for r in recs)
        print(f"PASS normalize: {len(recs)} hourly records, quality flags={sorted(flags)}, null PM2.5 hours={missing}")
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"FAIL normalize: {type(exc).__name__}: {exc}")
sys.exit(0 if ok else 1)
