"""Train + evaluate PM2.5 forecasters on the REAL Mumbai CPCB observations (Option 11 of the Windows launcher).

  python scripts/train_cpcb_models.py                 # full run (resumes from checkpoints if interrupted)
  python scripts/train_cpcb_models.py --quick         # tiny smoke run, writes to *quick_smoke* folders
  python scripts/train_cpcb_models.py --fresh         # ignore checkpoints and retrain everything
Needs no API key and no network: it reads data/cpcb/processed/mumbai_cpcb_pm25_hourly.csv (scripts/build_cpcb_dataset.py makes it).
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

REQUIRED = {"numpy": "numpy", "pandas": "pandas", "sklearn": "scikit-learn", "joblib": "joblib", "matplotlib": "matplotlib"}


def check_environment() -> bool:
    ok = True
    print(f"Python {sys.version.split()[0]} at {sys.executable}")
    for mod, pip_name in REQUIRED.items():
        try:
            m = importlib.import_module(mod)
            print(f"  [ok] {pip_name} {getattr(m, '__version__', '')}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"  [MISSING] {pip_name}: {e}")
    if not ok:
        print("Run START_HAWA_MODE.bat once (it installs the dependencies into backend\\.venv).")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=str(ROOT / "data" / "cpcb" / "processed" / "mumbai_cpcb_pm25_hourly.csv"))
    ap.add_argument("--quick", action="store_true", help="tiny smoke run (not a production result)")
    ap.add_argument("--fresh", action="store_true", help="ignore checkpoints")
    ap.add_argument("--no-rf", action="store_true", help="skip the bounded Random Forest comparison")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    print("=" * 66)
    print(" HAWA MODE - train/evaluate on REAL CPCB observations")
    print("=" * 66)
    if not check_environment():
        return 2
    csv = Path(a.csv)
    if not csv.is_file():
        print(f"ERROR: dataset not found: {csv}\nBuild it first (offline, from the bundled raw extract): python scripts\\build_cpcb_dataset.py")
        return 2
    header = csv.open("r", encoding="utf-8", errors="replace").readline().strip().split(",")
    need = {"station_id", "valid_time", "pm2_5_ug_m3"}
    if not need <= set(header):
        print(f"ERROR: schema check failed; missing columns {sorted(need - set(header))}. Found: {header}")
        return 2
    print(f"Schema check passed ({len(header)} columns).")
    from backend.intelligence.forecasting.cpcb_train import TrainConfig, run_training
    try:
        res = run_training(TrainConfig(csv_path=csv, quick=a.quick, force=a.fresh, include_random_forest=not a.no_rf, seed=a.seed))
    except KeyboardInterrupt:
        print("\nInterrupted. Completed steps are checkpointed; run again to resume where it stopped.")
        return 130
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"\nTRAINING FAILED: {type(e).__name__}: {e}\nCompleted steps are checkpointed; fix the problem and run again to resume. See the log in logs\\.")
        return 1
    print("\nSUMMARY_JSON " + json.dumps({"promoted": res["decision"]["promoted"], "candidate": res["decision"]["candidate"], "artifact": res["artifact"]["path"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
