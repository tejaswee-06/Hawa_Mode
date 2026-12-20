"""PM2.5 forecasting experiment: persistence vs Ridge vs Random Forest vs Gradient Boosting.

    python scripts/run_ml_evaluation.py                  # use curated data already collected
    python scripts/run_ml_evaluation.py --fetch-history  # first fetch Open-Meteo past_days=92 (needs internet)

Writes reports/ml/ml_evaluation_latest.json and .md. Never uses synthetic data.
If data are insufficient it says so and explains what is needed.
"""
import argparse
import dataclasses
import json

import _bootstrap  # noqa: F401
from _bootstrap import ROOT


def to_md(res: dict) -> str:
    lines = ["# Hawa Mode PM2.5 forecasting evaluation", "", f"Created: {res['created_at']}", f"Status: **{res['status']}**", ""]
    lines += ["## Data", "", "```", json.dumps(res.get("data_info"), indent=2), "```", ""]
    if res.get("what_is_needed"):
        lines += [f"**What is needed:** {res['what_is_needed']}", ""]
    for h in res.get("horizons", []):
        lines += [f"## Horizon {h['horizon_h']} h — {h['status']}", ""]
        if h["status"] != "evaluated":
            lines += [f"Usable rows: {h['usable_rows']} (required {h['required_rows']})", ""]
            continue
        lines += [f"Periods: {h['periods']}", f"Rolling-origin folds: {h['rolling_origin_folds']}", "",
                  "| Model | Rolling-origin MAE | Test MAE | Test RMSE | Test R² |", "|---|---|---|---|---|"]
        for m, t in h["test_metrics"].items():
            ro = h["rolling_origin_mae_ug_m3"].get(m)
            r2 = "n/a" if t["r2"] is None else f"{t['r2']:.3f}"
            lines.append(f"| {m} | {ro:.3f} | {t['mae_ug_m3']:.3f} | {t['rmse_ug_m3']:.3f} | {r2} |")
        lines += ["", f"Decision: {h['decision']}", ""]
    lines += ["## Limitations", ""] + [f"- {x}" for x in res.get("limitations", [])]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch-history", action="store_true", help="fetch Open-Meteo past_days=92 first (internet)")
    a = ap.parse_args()
    from backend.config import get_settings
    from backend.forecasting.evaluate import records_from_store, run_evaluation
    from backend.storage.factory import make_metrics, make_object_store
    from backend.storage.local_fs import LocalObjectStore
    from backend.storage.sqlite_store import SQLiteSnapshotStore
    s = get_settings()
    hist_dir = ROOT / "data" / "history"
    if a.fetch_history:
        from backend.ingestion.pipeline import run_ingestion
        hs = dataclasses.replace(s, past_days=92, forecast_days=1, hot_ttl_hours=24 * 120)
        run = run_ingestion(hs, LocalObjectStore(hist_dir), SQLiteSnapshotStore(hist_dir / "history.sqlite3"),
                            make_metrics(hs), force=True)
        print(f"history fetch: status={run['status']} errors={(run.get('collection') or {}).get('errors')}")
    records = records_from_store(make_object_store(s))
    if hist_dir.exists():
        records += records_from_store(LocalObjectStore(hist_dir))
    res = run_evaluation(records)
    out = ROOT / "reports" / "ml"
    out.mkdir(parents=True, exist_ok=True)
    (out / "ml_evaluation_latest.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "ml_evaluation_latest.md").write_text(to_md(res), encoding="utf-8")
    print(to_md(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
