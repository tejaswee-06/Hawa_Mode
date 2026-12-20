"""Rebuild the full processed CPCB dataset (training input) from the bundled raw extract. Offline.

    python scripts/build_cpcb_dataset.py
Input : data/cpcb/raw/xkdr_mumbai/pm25_observations_raw.csv.gz + stations_corridor_selected.csv
Output: data/cpcb/processed/mumbai_cpcb_pm25_hourly.csv  (~1 million hourly station rows, ~280 MB)
        data/cpcb/runtime/station_history_tail.csv.gz  (last 1 200 rows per station, used by the API)

The raw rows are XKDR India Air Quality Database / CPCB CAAQM observations (CC BY 4.0). They end on
2026-11-08 23:00 IST: historical data, never presented as current air quality.
"""
from __future__ import annotations

import _bootstrap  # noqa: F401
from _bootstrap import ROOT


def main() -> int:
    import pandas as pd
    from backend.intelligence.data_sources.xkdr_cpcb import normalize_measurements

    raw_dir = ROOT / "data" / "cpcb" / "raw" / "xkdr_mumbai"
    raw = pd.read_csv(raw_dir / "pm25_observations_raw.csv.gz")
    stations = pd.read_csv(raw_dir / "stations_corridor_selected.csv")
    print(f"raw rows: {len(raw):,} | stations: {stations['station_id'].nunique()}")
    out = normalize_measurements(raw, stations)
    proc = ROOT / "data" / "cpcb" / "processed"
    proc.mkdir(parents=True, exist_ok=True)
    out.to_csv(proc / "mumbai_cpcb_pm25_hourly.csv", index=False)
    print(f"processed -> {proc / 'mumbai_cpcb_pm25_hourly.csv'} ({len(out):,} rows, {out['valid_time'].min()} .. {out['valid_time'].max()})")
    t = out.assign(_t=pd.to_datetime(out["valid_time"], utc=True)).sort_values(["station_id", "_t"])
    tail = t.groupby("station_id").tail(1200)[["station_id", "station_name", "latitude", "longitude", "valid_time", "pm2_5_ug_m3", "quality_flag"]]
    rt = ROOT / "data" / "cpcb" / "runtime"
    rt.mkdir(parents=True, exist_ok=True)
    tail.to_csv(rt / "station_history_tail.csv.gz", index=False, compression="gzip")
    print(f"runtime history -> {rt / 'station_history_tail.csv.gz'} ({len(tail):,} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
