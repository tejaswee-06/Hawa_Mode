"""Run one live ingestion (Open-Meteo -> raw -> normalized -> SQLite/curated). Needs internet.

    python scripts/run_ingestion.py [--force]
Schedule it hourly with Windows Task Scheduler if the API is not running (the API
already refreshes every HAWA_INGEST_INTERVAL_MIN minutes while it is open).
"""
import argparse
import json

import _bootstrap  # noqa: F401


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-fetch even if this UTC hour was already collected")
    a = ap.parse_args()
    from backend.api.service import HawaService
    svc = HawaService()
    run = svc.ingest(force=a.force)
    print(json.dumps({k: run.get(k) for k in ("run_id", "status", "created_at")} |
                     {"errors": (run.get("collection") or {}).get("errors"),
                      "records": (run.get("normalization") or {}).get("records")}, indent=2))
    return 0 if run.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
