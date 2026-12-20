"""Real-CPCB PM2.5 training pipeline (Option 11).  Bounded, resumable, observable.

Why the old run "froze": the legacy evaluator refit Ridge x6 alphas, RandomForest x4 configs (120 trees) and optional
boosting inside hundreds of expanding-window rolling folds on ~6 years x 28 stations of hourly data, and printed nothing
between fits. Here:
  * hyper-parameter search is a fixed, small grid evaluated ONCE on the validation block (train -> val),
  * the model is refit once on train+val for the one-shot test, and once per rolling fold (5 folds, test period only),
  * every fit is checkpointed to disk (re-run = resume), logged, and a heartbeat prints while a fit runs.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import platform
import sys
import warnings
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import cpcb_models as M
from .cpcb_features import (
    FEATURE_NAMES, LEADS, MAX_LEAD, NUMERIC_FEATURES, FeatureTable, Split, assert_no_leakage, audit_dataframe,
    build_feature_table, dataset_fingerprint, hour_index_to_ts, load_cpcb_csv, make_split,
)

warnings.filterwarnings("ignore", message="An ill-conditioned matrix")  # benign: collinear lag features, alpha>0 regularises
ROOT = Path(__file__).resolve().parents[3]
MODEL_VERSION = "cpcb-pm25-v1.0"
NAMES = {"ridge": "ridge", "hgb": "hist_gradient_boosting", "pooled": "hist_gradient_boosting_pooled", "rf": "random_forest"}
WINDOWS = {"00-06": (0, 6), "06-12": (6, 12), "12-18": (12, 18), "18-24": (18, 24)}

DEFAULT_GATES = {
    "min_val_mae_gain_pct_each_horizon": 2.0,
    "min_test_mae_gain_pct_pooled": 5.0,
    "min_test_mae_gain_pct_each_horizon": 2.0,
    "min_test_rmse_gain_pct_each_horizon": 0.0,
    "bootstrap_ci95_low_must_exceed": 0.0,
    "min_rolling_fold_win_fraction_each_horizon": 0.8,
    "max_station_worse_fraction_each_horizon": 0.2,
    "min_station_rows_for_gate": 2000,
    "time_windows_must_not_degrade": True,
    "must_beat_seasonal_persistence_each_horizon": True,
}


@dataclass
class TrainConfig:
    csv_path: Path = ROOT / "data" / "cpcb" / "processed" / "mumbai_cpcb_pm25_hourly.csv"
    models_dir: Path = ROOT / "models"
    reports_dir: Path = ROOT / "reports"
    logs_dir: Path = ROOT / "logs"
    ckpt_root: Path = ROOT / "data" / "cache" / "cpcb_checkpoints"
    quick: bool = False          # tiny smoke run: strided rows, few trees/iterations, 2 folds; writes to *_quick folders
    force: bool = False          # ignore checkpoints
    seed: int = 0
    train_frac: float = 0.6
    val_frac: float = 0.2
    n_folds: int = 5
    n_holdout_stations: int = 6
    pooled_stride: int = 2
    include_random_forest: bool = True
    refit_all: bool = True
    n_boot: int = 1000
    gates: dict = field(default_factory=lambda: dict(DEFAULT_GATES))

    def __post_init__(self):
        for f in ("csv_path", "models_dir", "reports_dir", "logs_dir", "ckpt_root"):
            setattr(self, f, Path(getattr(self, f)))
        if self.quick:
            self.n_folds = 2
            self.n_holdout_stations = 3
            self.n_boot = 200
            self.pooled_stride = 8
            self.models_dir = self.models_dir / "quick_smoke"
            self.reports_dir = self.reports_dir / "quick_smoke"
            self.ckpt_root = self.ckpt_root / "quick"


def _scaled(cfg: TrainConfig, hgb: dict) -> dict:
    return {**hgb, "max_iter": min(hgb["max_iter"], 25)} if cfg.quick else dict(hgb)


# ============================================================================== infrastructure
def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _atomic_joblib(obj, path: Path, compress: int = 3) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    joblib.dump(obj, tmp, compress=compress)
    os.replace(tmp, path)


class _Run:
    def __init__(self, cfg: TrainConfig):
        self.cfg = cfg
        self.t0 = time.perf_counter()
        cfg.logs_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_path = cfg.logs_dir / f"train_cpcb_{stamp}{'_quick' if cfg.quick else ''}.log"
        self.logger = logging.getLogger(f"hawa.cpcb.{stamp}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        self.logger.handlers.clear()
        fh = logging.FileHandler(self.log_path, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        ch = logging.StreamHandler(sys.stdout)
        ch.setFormatter(logging.Formatter("%(message)s"))
        self.logger.addHandler(fh)
        self.logger.addHandler(ch)
        self.ckpt: Path | None = None
        self.n_fit = 0
        self.total_fit = 0

    # ---- logging
    def elapsed(self) -> str:
        s = int(time.perf_counter() - self.t0)
        return f"{s // 60:02d}:{s % 60:02d}"

    def log(self, msg: str) -> None:
        self.logger.info(f"[{self.elapsed()}] {msg}")
        for h in self.logger.handlers:
            h.flush()

    @contextlib.contextmanager
    def stage(self, name: str):
        self.log(f"=== {name} ===")
        t = time.perf_counter()
        yield
        self.log(f"--- done: {name} ({time.perf_counter() - t:.1f}s) ---")

    @contextlib.contextmanager
    def heartbeat(self, label: str, every: float = 15.0):
        stop = threading.Event()
        t = time.perf_counter()

        def beat():
            while not stop.wait(every):
                self.log(f"    ... still working: {label} ({time.perf_counter() - t:.0f}s so far)")

        th = threading.Thread(target=beat, daemon=True)
        th.start()
        try:
            yield
        finally:
            stop.set()
            th.join(timeout=1)

    # ---- checkpoints
    def ck_path(self, key: str, ext: str) -> Path:
        return self.ckpt / f"{key}.{ext}"

    def cached_json(self, key: str, fn):
        p = self.ck_path(key, "json")
        if p.is_file() and not self.cfg.force:
            return json.loads(p.read_text(encoding="utf-8"))
        v = fn()
        _atomic_write_text(p, json.dumps(v))
        return v

    def cached_obj(self, key: str, fn):
        p = self.ck_path(key, "joblib")
        if p.is_file() and not self.cfg.force:
            try:
                return joblib.load(p), True
            except Exception:  # corrupt/partial checkpoint -> recompute
                self.log(f"    checkpoint {p.name} unreadable; recomputing")
        v = fn()
        _atomic_joblib(v, p)
        return v, False

    def fit_tick(self, label: str) -> str:
        self.n_fit += 1
        return f"[fit {self.n_fit}/~{self.total_fit}] {label}"


# ============================================================================== metrics helpers
def _mae(y, p) -> float:
    return float(np.mean(np.abs(y - p)))


def _rmse(y, p) -> float:
    return float(np.sqrt(np.mean((y - p) ** 2)))


def _gain(base: float, other: float) -> float:
    return float((base - other) / base * 100.0) if base > 0 else float("nan")


def _hm(y, p) -> dict:
    return {"mae": round(_mae(y, p), 4), "rmse": round(_rmse(y, p), 4), "n": int(len(y))}


def per_horizon(tab: FeatureTable, idx: np.ndarray, P: np.ndarray, mask_kind: str, okc, okw) -> dict[int, dict]:
    """Metrics per horizon on identical rows. P is [len(idx), 6] absolute predictions aligned with idx."""
    ok = (okc if mask_kind == "common" else okw)[idx]
    out = {}
    for j, h in enumerate(LEADS):
        m = ok[:, j]
        out[h] = _hm(tab.Y[idx[m], j].astype(np.float64), P[m, j].astype(np.float64))
    return out


# ============================================================================== pipeline
def run_training(cfg: TrainConfig) -> dict:
    R = _Run(cfg)
    R.log("HAWA MODE - real CPCB PM2.5 training pipeline")
    R.log(f"log file: {R.log_path}")
    R.log(f"mode: {'QUICK SMOKE (not a production run)' if cfg.quick else 'FULL'}; python {platform.python_version()}; "
          f"cpu cores: {os.cpu_count()}")
    import sklearn
    R.log(f"numpy {np.__version__}, pandas {pd.__version__}, scikit-learn {sklearn.__version__}, joblib {joblib.__version__}")

    # ---------------------------------------------------------------- 1. dataset
    with R.stage("1/9 Load + validate real CPCB dataset"):
        if not cfg.csv_path.is_file():
            raise FileNotFoundError(f"CPCB CSV not found: {cfg.csv_path}")
        fp = dataset_fingerprint(cfg.csv_path)
        R.log(f"file: {cfg.csv_path.name}  size: {fp['size_bytes'] / 1e6:.1f} MB")
        df = load_cpcb_csv(cfg.csv_path)
        R.log(f"loaded {len(df):,} rows, {df['station_id'].nunique()} stations, memory {df.memory_usage(deep=True).sum() / 1e6:.0f} MB")
        audit = audit_dataframe(df)
        fp["rows"] = int(len(df))
        fp["stations"] = int(audit["stations"])
        fp["per_station_rows_sha256"] = hashlib.sha256(json.dumps({s["station_id"]: s["rows"] for s in audit["per_station"]}, sort_keys=True).encode()).hexdigest()
        key = hashlib.sha256((json.dumps(fp, sort_keys=True) + json.dumps({"q": cfg.quick, "seed": cfg.seed, "tf": cfg.train_frac, "vf": cfg.val_frac,
                                                                         "nf": cfg.n_folds, "hs": cfg.n_holdout_stations, "ps": cfg.pooled_stride,
                                                                         "rf": cfg.include_random_forest, "ver": MODEL_VERSION, "feat": FEATURE_NAMES,
                                                                         "grid": [M.RIDGE_ALPHAS, M.HGB_CONFIGS, M.HGB_POOLED_CONFIG, M.RF_CONFIG]},
                                                                        sort_keys=True, default=str)).encode()).hexdigest()[:12]
        R.ckpt = cfg.ckpt_root / key
        R.ckpt.mkdir(parents=True, exist_ok=True)
        R.log(f"dataset+config fingerprint: {key}  (checkpoints: {R.ckpt})")
        R.log(f"timestamps: {audit['timestamp_min_local']} -> {audit['timestamp_max_local']}  ({audit['timezone']})")
        R.log(f"duplicates={audit['duplicate_station_time_rows']}  missing_pm25={audit['missing_pm25_rows']}  negative={audit['negative_pm25_rows']}  "
              f"zero={audit['zero_pm25_rows']}  max={audit['pm25_max']:.1f}  >=500 ug/m3: {audit['rows_ge_extreme_threshold']['n']} (kept, not removed)")
        R.log(f"missing hourly slots inside station ranges (left missing, not filled): {audit['total_missing_hourly_slots_within_station_ranges']:,}")
        R.log(f"weather features available: {audit['weather_features_available']} -> excluded from model features")
        if audit["station_coordinate_inconsistent"]:
            raise ValueError(f"inconsistent station coordinates: {audit['station_coordinate_inconsistent']}")
        if audit["duplicate_station_time_rows"]:
            R.log("    WARNING: duplicate station-time rows present; last observation kept per station-hour")
        station_meta = {}
        if "latitude" in df:
            for sid, g in df.groupby("station_id", observed=True):
                station_meta[str(sid)] = {"station_name": str(g["station_name"].iloc[0]) if "station_name" in g else None,
                                          "latitude": float(g["latitude"].iloc[0]), "longitude": float(g["longitude"].iloc[0])}
        _write_audit(cfg, audit)

    # ---------------------------------------------------------------- 2. features
    with R.stage("2/9 Feature generation (per-station, past-only, float32)"):
        tab, fstats = build_feature_table(df)
        del df
        S_NAMES = tab.station_names
        n_st = len(S_NAMES)
        R.log(f"features ({len(FEATURE_NAMES)}): {', '.join(FEATURE_NAMES)}")
        R.log(f"hourly-grid rows {fstats['hourly_grid_rows']:,}; structurally missing hours {fstats['missing_on_grid']:,}; "
              f"origin rows kept (observed PM2.5 at origin) {tab.n:,}; table {tab.X.nbytes / 1e6:.0f} MB")
        okw = np.isfinite(tab.Y)
        okc = okw & np.isfinite(tab.S)
        sp = make_split(tab.th, cfg.train_frac, cfg.val_frac)
        leak = assert_no_leakage(tab, sp)
        msk = sp.masks(tab.th)
        tr_i, va_i, te_i = (np.flatnonzero(msk[k]) for k in ("train", "val", "test"))
        R.log(f"split (chronological, purged by {sp.gap_h}h): train {len(tr_i):,} | validation {len(va_i):,} | test {len(te_i):,} origin rows")
        R.log(f"  validation starts {sp.to_dict()['val_start']};  test starts {sp.to_dict()['test_start']};  leakage checks: {leak}")
        for j, h in enumerate(LEADS):
            R.log(f"  +{h}h eval rows (identical for every model): val {int(okc[va_i, j].sum()):,}  test {int(okc[te_i, j].sum()):,}")
        stride = 6 if cfg.quick else 1
        trq = tr_i[::stride]  # quick mode trains on a strided subset
        R.total_fit = 24 + 18 + 1 + (6 if cfg.include_random_forest else 0) + 6 + 6 + 1 + (6 if cfg.include_random_forest else 0) + cfg.n_folds * 12 + 6 + (6 if cfg.refit_all else 0)
        R.log(f"planned model fits (upper bound): ~{R.total_fit}")

    P: dict[str, dict] = {}   # test predictions by model name
    val_tbl: dict[str, dict] = {}

    # ---------------------------------------------------------------- 3. baselines
    with R.stage("3/9 Baselines (persistence, 24h seasonal persistence)"):
        base_val = {"persistence": M.persistence_predict(tab.X[va_i]), "seasonal_persistence": tab.S[va_i]}
        for n, p in base_val.items():
            val_tbl[n] = {"per_h": per_horizon(tab, va_i, p, "common", okc, okw)}
            R.log(f"  {n}: validation MAE by horizon " + ", ".join(f"+{h}h {val_tbl[n]['per_h'][h]['mae']:.2f}" for h in LEADS))
        P["persistence"] = M.persistence_predict(tab.X[te_i])
        P["seasonal_persistence"] = tab.S[te_i].copy()

    # ---------------------------------------------------------------- 4. validation search
    with R.stage("4/9 Bounded validation search (fit on train, score on validation)"):
        search: list[dict] = []

        def val_score(kind_label: str, est_by_h: dict, cfg_desc: dict, secs: float):
            ph = est_by_h
            mean_mae = float(np.mean([ph[h]["mae"] for h in LEADS]))
            search.append({"model": kind_label, "config": cfg_desc, "mean_val_mae": round(mean_mae, 4), "per_h": ph, "fit_seconds": round(secs, 1)})
            R.log(f"    -> val MAE mean {mean_mae:.3f} | " + ", ".join(f"+{h}h {ph[h]['mae']:.2f}" for h in LEADS))

        def per_h_search(kind: str, label: str, cfg_one: dict, use_idx):
            t = time.perf_counter()
            ph, ph_wide = {}, {}
            for j, h in enumerate(LEADS):
                def work(j=j, h=h):
                    with R.heartbeat(f"{label} +{h}h"):
                        est, n = M.fit_horizon_model(kind, cfg_one, n_st, tab.X, tab.Y, use_idx, j, seed=cfg.seed)
                    spec = {"pooled": False, "use_station": True, "models": {h: est}}
                    p = M.predict_spec(spec, tab.X[va_i], leads=(h,))
                    m = okc[va_i, j]
                    return {"mae": round(_mae(tab.Y[va_i[m], j], p[m, 0]), 4), "rmse": round(_rmse(tab.Y[va_i[m], j], p[m, 0]), 4), "n": int(m.sum()), "n_train": int(n)}
                ck = f"val_{label}_h{h}"
                had = R.ck_path(ck, "json").is_file() and not cfg.force
                if not had:
                    R.log(R.fit_tick(f"{label} horizon +{h}h: fitting"))
                res = R.cached_json(ck, work)
                if had:
                    R.log(f"    resumed {label} +{h}h from checkpoint (val MAE {res['mae']:.2f})")
                ph[h] = res
            val_score(label.split("@")[0], ph, cfg_one, time.perf_counter() - t)
            search[-1]["label"] = label
            return search[-1]

        R.log(f"Ridge (residual target): alphas {list(M.RIDGE_ALPHAS)}")
        for a in M.RIDGE_ALPHAS:
            per_h_search("ridge", f"ridge@alpha={a:g}", {"alpha": a}, trq)
        R.log(f"HistGradientBoosting per-horizon: {list(M.HGB_CONFIGS)}")
        for name, c in M.HGB_CONFIGS.items():
            per_h_search("hgb", f"{name}", _scaled(cfg, c), trq)
        # pooled multi-horizon
        R.log("HistGradientBoosting pooled multi-horizon (one model, lead time as a feature)")
        pc = _scaled(cfg, M.HGB_POOLED_CONFIG)

        def pooled_val():
            with R.heartbeat("pooled HGB"):
                est, n = M.fit_pooled_hgb(pc, tab.X, tab.Y, trq, stride=cfg.pooled_stride, seed=cfg.seed)
            spec = {"pooled": True, "use_station": True, "models": {0: est}}
            p = M.predict_spec(spec, tab.X[va_i])
            return {"per_h": {str(h): v for h, v in per_horizon(tab, va_i, p, "common", okc, okw).items()}, "n_train": int(n)}
        had = R.ck_path("val_pooled", "json").is_file() and not cfg.force
        if not had:
            R.log(R.fit_tick("pooled HGB: fitting"))
        t = time.perf_counter()
        r = R.cached_json("val_pooled", pooled_val)
        val_score("hgb_pooled", {int(h): v for h, v in r["per_h"].items()}, pc, time.perf_counter() - t)
        search[-1]["label"] = "hgb_pooled"
        if cfg.include_random_forest:
            rc = dict(M.RF_CONFIG)
            if cfg.quick:
                rc.update(n_estimators=8, train_stride=4)
            R.log(f"RandomForest (bounded: {rc['n_estimators']} trees, depth {rc['max_depth']}, trained on every {rc['train_stride']}th origin)")
            per_h_search("rf", "random_forest", rc, trq)
        else:
            R.log("RandomForest skipped by configuration.")

    # ---------------------------------------------------------------- 5. selection
    with R.stage("5/9 Model selection on VALIDATION only"):
        def best_of(prefix_labels):
            c = [s for s in search if s["label"] in prefix_labels]
            return min(c, key=lambda s: s["mean_val_mae"])
        ridge_best = best_of([f"ridge@alpha={a:g}" for a in M.RIDGE_ALPHAS])
        hgb_best = best_of(list(M.HGB_CONFIGS))
        pooled_best = best_of(["hgb_pooled"])
        fam = {"ridge": ridge_best, "hgb": hgb_best, "pooled": pooled_best}
        if cfg.include_random_forest:
            fam["rf"] = best_of(["random_forest"])
        for k, s in fam.items():
            R.log(f"  family {NAMES[k]:32s} best config {s['label']:22s} mean val MAE {s['mean_val_mae']:.3f}")
        pers_val = float(np.mean([val_tbl['persistence']['per_h'][h]['mae'] for h in LEADS]))
        seas_val = float(np.mean([val_tbl['seasonal_persistence']['per_h'][h]['mae'] for h in LEADS]))
        R.log(f"  persistence mean val MAE {pers_val:.3f}; seasonal persistence {seas_val:.3f}")
        cand_key = min(fam, key=lambda k: fam[k]["mean_val_mae"])
        cand = fam[cand_key]
        R.log(f"  selected candidate on validation: {NAMES[cand_key]} ({cand['label']}), mean val MAE {cand['mean_val_mae']:.3f} "
              f"= {_gain(pers_val, cand['mean_val_mae']):.1f}% better than persistence")
        ph_pool = {h: pooled_best["per_h"][h]["mae"] for h in LEADS}
        ph_sep = {h: hgb_best["per_h"][h]["mae"] for h in LEADS}
        R.log("  pooled vs separate-per-horizon HGB (val MAE): " + ", ".join(f"+{h}h {ph_pool[h]:.2f} vs {ph_sep[h]:.2f}" for h in LEADS))

    # ---------------------------------------------------------------- 6. one-shot test
    trv_i = np.flatnonzero(msk["train"] | msk["val"])            # train+val (already purged against test)
    trv_q = trv_i[::stride]
    with R.stage("6/9 Final one-shot TEST (refit on train+validation, predict untouched test block)"):
        def fam_cfg(k):
            s = fam[k]
            return s["config"]
        for k in fam:
            name = NAMES[k]
            cols = np.empty((len(te_i), len(LEADS)), dtype=np.float32)
            if k == "pooled":
                def work():
                    with R.heartbeat("test fit pooled HGB"):
                        est, _ = M.fit_pooled_hgb(fam_cfg(k), tab.X, tab.Y, trv_q, stride=cfg.pooled_stride, seed=cfg.seed)
                    return M.predict_spec({"pooled": True, "use_station": True, "models": {0: est}}, tab.X[te_i])
                had = R.ck_path("test_pooled", "joblib").is_file() and not cfg.force
                if not had:
                    R.log(R.fit_tick(f"test: {name}"))
                cols, _ = R.cached_obj("test_pooled", work)
            else:
                kind = {"ridge": "ridge", "hgb": "hgb", "rf": "rf"}[k]
                for j, h in enumerate(LEADS):
                    def work(j=j, h=h, kind=kind, k=k):
                        with R.heartbeat(f"test fit {name} +{h}h"):
                            est, _ = M.fit_horizon_model(kind, fam_cfg(k), n_st, tab.X, tab.Y, trv_q, j, seed=cfg.seed)
                        return M.predict_spec({"pooled": False, "use_station": True, "models": {h: est}}, tab.X[te_i], leads=(h,))[:, 0]
                    ck = f"test_{k}_h{h}"
                    had = R.ck_path(ck, "joblib").is_file() and not cfg.force
                    if not had:
                        R.log(R.fit_tick(f"test: {name} +{h}h"))
                    cols[:, j], _ = R.cached_obj(ck, work)
            P[name] = cols
            ph = per_horizon(tab, te_i, cols, "common", okc, okw)
            R.log(f"  TEST {name}: " + ", ".join(f"+{h}h MAE {ph[h]['mae']:.2f}" for h in LEADS))
        for n in ("persistence", "seasonal_persistence"):
            ph = per_horizon(tab, te_i, P[n], "common", okc, okw)
            R.log(f"  TEST {n}: " + ", ".join(f"+{h}h MAE {ph[h]['mae']:.2f}" for h in LEADS))

    cand_name = NAMES[cand_key]

    # ---------------------------------------------------------------- 7. rolling origin
    with R.stage(f"7/9 Rolling-origin evaluation ({cfg.n_folds} chronological folds across the test period, retrained per fold)"):
        u = np.unique(tab.th[te_i])
        edges = [int(u[int(len(u) * k / cfg.n_folds)]) for k in range(cfg.n_folds)] + [int(u[-1]) + 1]
        folds = []
        roll_models = [cand_key] + (["ridge"] if cand_key != "ridge" else [])
        for f in range(cfg.n_folds):
            a, b = edges[f], edges[f + 1]
            blk = np.flatnonzero((tab.th >= a) & (tab.th < b))
            ftr = np.flatnonzero(tab.th + MAX_LEAD < a)[::stride]
            R.log(f"  fold {f + 1}/{cfg.n_folds}: {hour_index_to_ts(a):%Y-%m-%d} -> {hour_index_to_ts(b - 1):%Y-%m-%d}; train rows {len(ftr):,}, eval rows {len(blk):,}")
            fold_preds = {"persistence": M.persistence_predict(tab.X[blk]), "seasonal_persistence": tab.S[blk]}
            for k in roll_models:
                name = NAMES[k]
                cols = np.empty((len(blk), 6), dtype=np.float32)
                if k == "pooled":
                    def work():
                        with R.heartbeat(f"fold {f + 1} pooled HGB"):
                            est, _ = M.fit_pooled_hgb(fam_cfg(k), tab.X, tab.Y, ftr, stride=cfg.pooled_stride, seed=cfg.seed)
                        return M.predict_spec({"pooled": True, "use_station": True, "models": {0: est}}, tab.X[blk])
                    ck = f"fold{f}_pooled"
                    if not (R.ck_path(ck, "joblib").is_file() and not cfg.force):
                        R.log(R.fit_tick(f"fold {f + 1}: {name}"))
                    cols, _ = R.cached_obj(ck, work)
                else:
                    kind = {"ridge": "ridge", "hgb": "hgb", "rf": "rf"}[k]
                    for j, h in enumerate(LEADS):
                        def work(j=j, h=h, kind=kind, k=k):
                            with R.heartbeat(f"fold {f + 1} {name} +{h}h"):
                                est, _ = M.fit_horizon_model(kind, fam_cfg(k), n_st, tab.X, tab.Y, ftr, j, seed=cfg.seed)
                            return M.predict_spec({"pooled": False, "use_station": True, "models": {h: est}}, tab.X[blk], leads=(h,))[:, 0]
                        ck = f"fold{f}_{k}_h{h}"
                        if not (R.ck_path(ck, "joblib").is_file() and not cfg.force):
                            R.log(R.fit_tick(f"fold {f + 1}: {name} +{h}h"))
                        cols[:, j], _ = R.cached_obj(ck, work)
                fold_preds[name] = cols
            met = {n: per_horizon(tab, blk, p, "common", okc, okw) for n, p in fold_preds.items()}
            folds.append({"fold": f + 1, "eval_start": str(hour_index_to_ts(a)), "eval_end": str(hour_index_to_ts(b - 1)), "n_train_rows": int(len(ftr)),
                          "n_eval_rows": int(len(blk)), "metrics_by_horizon": {n: {str(h): v for h, v in m.items()} for n, m in met.items()}})
            R.log("    MAE mean over horizons: " + ", ".join(f"{n} {np.mean([m[h]['mae'] for h in LEADS]):.2f}" for n, m in met.items()))

    # ---------------------------------------------------------------- 8. holdout stations
    with R.stage("8/9 Station-held-out diagnostic (unseen monitoring stations; station-agnostic model)"):
        rows_per = np.bincount(tab.station_code[te_i], minlength=n_st)
        eligible = [i for i in range(n_st) if rows_per[i] >= 10000]
        hold = eligible[2::max(1, len(eligible) // cfg.n_holdout_stations)][: cfg.n_holdout_stations]
        hold_names = [S_NAMES[i] for i in hold]
        R.log(f"  held-out stations (never seen in training): {hold_names}")
        trn_h = trv_q[~np.isin(tab.station_code[trv_q], hold)]
        te_h_mask = np.isin(tab.station_code[te_i], hold)
        te_h = te_i[te_h_mask]
        hcfg = fam["hgb"]["config"]
        hold_cols = np.empty((len(te_h), 6), dtype=np.float32)
        for j, h in enumerate(LEADS):
            def work(j=j, h=h):
                with R.heartbeat(f"held-out +{h}h"):
                    est, _ = M.fit_horizon_model("hgb", hcfg, n_st, tab.X, tab.Y, trn_h, j, use_station=False, seed=cfg.seed)
                return M.predict_spec({"pooled": False, "use_station": False, "models": {h: est}}, tab.X[te_h], leads=(h,))[:, 0]
            ck = f"holdout_h{h}"
            if not (R.ck_path(ck, "joblib").is_file() and not cfg.force):
                R.log(R.fit_tick(f"held-out stations: HGB(station-agnostic) +{h}h"))
            hold_cols[:, j], _ = R.cached_obj(ck, work)
        hold_pers = M.persistence_predict(tab.X[te_h])
        ph_h = per_horizon(tab, te_h, hold_cols, "common", okc, okw)
        ph_p = per_horizon(tab, te_h, hold_pers, "common", okc, okw)
        ph_seen = per_horizon(tab, te_h, P[cand_name][te_h_mask], "common", okc, okw)
        holdout = {"stations": hold_names, "model": f"hist_gradient_boosting ({fam['hgb']['label']}), station id NOT used",
                   "unseen_station_model": {str(h): ph_h[h] for h in LEADS}, "persistence": {str(h): ph_p[h] for h in LEADS},
                   "selected_candidate_on_same_rows_stations_seen_in_training": {str(h): ph_seen[h] for h in LEADS},
                   "mae_gain_vs_persistence_pct": {str(h): round(_gain(ph_p[h]["mae"], ph_h[h]["mae"]), 2) for h in LEADS}}
        R.log("  unseen-station MAE gain vs persistence: " + ", ".join(f"+{h}h {holdout['mae_gain_vs_persistence_pct'][str(h)]:.1f}%" for h in LEADS))

    # ---------------------------------------------------------------- 9. analysis, decision, artifact
    with R.stage("9/9 Analysis, promotion decision, model artifact, reports"):
        from .cpcb_reporting import analyse_and_write
        result = analyse_and_write(R, cfg, tab, sp, te_i, va_i, P, val_tbl, search, fam, cand_key, folds, holdout, okc, okw, audit, fp, fstats, leak,
                                   station_meta, hold_names)

        # ---- final production-style artifact (refit on ALL data with the selected config)
        art = _build_and_save_artifact(R, cfg, tab, S_NAMES, fam, cand_key, station_meta, fp, sp, result)
        result["artifact"] = art
        from .cpcb_reporting import finalize_reports
        outputs = finalize_reports(R, cfg, result)
        result["outputs"] = outputs

    R.log("")
    R.log("============================ FINAL DECISION ============================")
    d = result["decision"]
    R.log(f"best model (selected on validation): {cand_name}")
    R.log(f"production promotion: {'PROMOTED' if d['promoted'] else 'NOT PROMOTED (experimental artifact; provider forecast remains the fallback)'}")
    for r_ in d["rationale"]:
        R.log(f"  - {r_}")
    R.log("TEST MAE/RMSE (ug/m3) by horizon [model vs persistence]:")
    for h in LEADS:
        m_, p_ = result["test"][cand_name][str(h)], result["test"]["persistence"][str(h)]
        R.log(f"  +{h}h  MAE {m_['mae']:.2f} vs {p_['mae']:.2f}   RMSE {m_['rmse']:.2f} vs {p_['rmse']:.2f}   gain {_gain(p_['mae'], m_['mae']):.1f}%")
    R.log("outputs:")
    for k_, v_ in outputs.items():
        R.log(f"  {k_}: {v_}")
    R.log(f"model artifact: {art['path']}")
    R.log(f"training log: {R.log_path}")
    R.log(f"TRAINING COMPLETED in {R.elapsed()} (mm:ss)")
    result["log_path"] = str(R.log_path)
    return result


# ============================================================================== helpers used above
def _write_audit(cfg: TrainConfig, audit: dict) -> None:
    out = cfg.reports_dir / "data_quality" / "cpcb_data_audit.json"
    _atomic_write_text(out, json.dumps(audit, indent=2))


def _build_and_save_artifact(R: _Run, cfg: TrainConfig, tab: FeatureTable, station_names: list[str], fam: dict, cand_key: str,
                             station_meta: dict, fp: dict, sp: Split, result: dict) -> dict:
    """Refit the selected configuration on ALL available data, serialize atomically, verify the round trip."""
    n_st = len(station_names)
    all_i = np.arange(tab.n)[:: (6 if cfg.quick else 1)]
    s = fam[cand_key]
    c = s["config"]
    models: dict[int, object] = {}
    if not cfg.refit_all:
        raise NotImplementedError("refit_all=False is not supported; the artifact is always refit on all data")
    if cand_key == "pooled":
        R.log(R.fit_tick("final refit (all data): pooled HGB"))
        with R.heartbeat("final refit pooled"):
            est, n = M.fit_pooled_hgb(c, tab.X, tab.Y, all_i, stride=cfg.pooled_stride, seed=cfg.seed)
        models[0] = est
        pooled = True
    else:
        kind = {"ridge": "ridge", "hgb": "hgb", "rf": "rf"}[cand_key]
        pooled = False
        for j, h in enumerate(LEADS):
            def work(j=j, h=h):
                with R.heartbeat(f"final refit {NAMES[cand_key]} +{h}h"):
                    return M.fit_horizon_model(kind, c, n_st, tab.X, tab.Y, all_i, j, seed=cfg.seed)[0]
            ck = f"final_{cand_key}_h{h}"
            if not (R.ck_path(ck, "joblib").is_file() and not cfg.force):
                R.log(R.fit_tick(f"final refit (all data): {NAMES[cand_key]} +{h}h"))
            models[h], _ = R.cached_obj(ck, work)
    spec = {"kind": NAMES[cand_key], "pooled": pooled, "use_station": True, "models": models}
    d = result["decision"]
    th_min, th_max = int(tab.th.min()), int(tab.th.max())
    metadata = {
        "model_version": MODEL_VERSION,
        "model_name": NAMES[cand_key],
        "status": "production" if d["promoted"] else "experimental",
        "promoted": bool(d["promoted"]),
        "promotion_note": ("Passed every pre-registered gate." if d["promoted"] else
                           "Did NOT pass every pre-registered gate; experimental only. Hawa Mode keeps using the provider-forecast / deterministic fallback."),
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "target": "pm2_5_ug_m3 at origin + h hours (CPCB CAAQM station observations), predicted as residual from current PM2.5",
        "forecast_horizons_hours": list(LEADS),
        "feature_order": list(FEATURE_NAMES),
        "numeric_features": list(NUMERIC_FEATURES),
        "categorical_feature": "station_code",
        "weather_features": "none (CPCB extract has no weather; not fabricated)",
        "preprocessing": ("Ridge: median imputation + missing indicators + standardisation + station one-hot (inside pipeline). "
                          "HistGradientBoosting: native NaN handling + native categorical station. No target scaling. Forecast = max(0, pm25_t0 + predicted_residual)."),
        "station_encoding": {s_: i for i, s_ in enumerate(station_names)},
        "training_data_period_ist": {"first_origin": str(hour_index_to_ts(th_min)), "last_origin": str(hour_index_to_ts(th_max))},
        "evaluation_split": sp.to_dict(),
        "refit_note": "Evaluation metrics come from the train(+val)-only fits; the shipped artifact is refit on ALL available data with the same configuration.",
        "training_configuration": {"selected": s["label"], "config": c, "seed": cfg.seed, "quick_smoke_run": cfg.quick,
                                   "search_space": {"ridge_alphas": list(M.RIDGE_ALPHAS), "hgb": M.HGB_CONFIGS, "hgb_pooled": M.HGB_POOLED_CONFIG, "rf": M.RF_CONFIG}},
        "dataset_fingerprint": fp,
        "expected_inference_input": {
            "format": "table with columns station_id (str, one of station_encoding), valid_time (ISO-8601; naive = Asia/Kolkata), pm2_5_ug_m3 (float >= 0 or null)",
            "history": "hourly observations per station; >= 7 days recommended (lags up to 168h; missing lags are tolerated)",
            "origin": "the latest observation hour of each station (or an explicit origin hour that has an observation)",
            "output": "pm2_5_ug_m3 forecasts for +1..+6 h per station",
        },
        "licence": "Data: XKDR India Air Quality Database / CPCB CAAQM, CC BY 4.0 (attribute XKDR Forum and CPCB CAAQM).",
        "validation_summary": result["decision"].get("summary", {}),
    }
    bundle = {"format_version": 1, "spec": spec, "feature_names": list(FEATURE_NAMES), "leads": list(LEADS),
              "station_to_code": metadata["station_encoding"], "station_meta": station_meta, "metadata": metadata}

    models_dir = cfg.models_dir
    path = models_dir / "mumbai_cpcb_pm25_forecaster.joblib"
    meta_path = models_dir / "mumbai_cpcb_pm25_forecaster.meta.json"
    models_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    rng = np.random.default_rng(cfg.seed)
    probe = tab.X[rng.choice(tab.n, size=min(2000, tab.n), replace=False)]
    p_before = M.predict_spec(spec, probe)
    R.log(f"saving model artifact (atomic write via temp file): {path}")
    joblib.dump(bundle, tmp, compress=3)
    try:
        re = joblib.load(tmp)
        p_after = M.predict_spec(re["spec"], probe)
        same = bool(np.allclose(p_before, p_after, rtol=0, atol=1e-6))
        if not same:
            raise RuntimeError("predictions differ after serialization round-trip; keeping previous artifact")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, path)
    _atomic_write_text(meta_path, json.dumps(metadata, indent=2))
    re2 = joblib.load(path)
    same2 = bool(np.allclose(p_before, M.predict_spec(re2["spec"], probe), rtol=0, atol=1e-6))
    R.log(f"round-trip check: reload OK, predictions identical before/after serialization: {same2} ({len(probe)} probe rows x 6 horizons)")
    return {"path": str(path), "meta_path": str(meta_path), "size_mb": round(path.stat().st_size / 1e6, 2), "status": metadata["status"],
            "roundtrip_identical": same2, "n_probe_rows": int(len(probe))}
