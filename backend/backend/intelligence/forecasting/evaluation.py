"""PM2.5 forecasting experiment: persistence vs Ridge vs Random Forest (and Gradient Boosting only if data justify it).

Protocol (docs/forecasting_methodology.md):
 1. Chronological 60/20/20 split by origin time with per-row label purge.
 2. Hyper-parameters chosen on the validation block only.
 3. Rolling-origin (expanding window) evaluation on the development period (train+val) with fixed hyper-parameters.
 4. Final refit on train+val, one-shot evaluation on the untouched test block.
 5. Paired moving-block bootstrap of the MAE difference vs persistence.
 6. Promotion only if every pre-declared criterion passes; otherwise the provider forecast stays in production.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .dataset import FEATURE_COLUMNS, LEADS, DataAudit, build_supervised
from .gradient_boosting import gb_config, make_gradient_boosting
from .persistence import PersistenceModel
from .random_forest import make_random_forest, rf_config
from .ridge import make_ridge, ridge_config
from .validation import (
    ChronologicalSplit,
    audit_feature_timing,
    chronological_split,
)

log = logging.getLogger("hawa.forecasting")


# ----------------------------------------------------------------------------- metrics
def mae(y_true, y_pred) -> float:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    if y_true.shape != y_pred.shape or y_true.size == 0:
        raise ValueError("y_true and y_pred must be non-empty and the same shape")
    return float(np.mean(np.abs(y_true - y_pred)))


def rmse(y_true, y_pred) -> float:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    if y_true.shape != y_pred.shape or y_true.size == 0:
        raise ValueError("y_true and y_pred must be non-empty and the same shape")
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def _metrics(y, p) -> dict:
    return {"mae_ug_m3": round(mae(y, p), 4), "rmse_ug_m3": round(rmse(y, p), 4), "n": int(len(y))}


def _improvement_pct(base: float, other: float) -> float:
    return float((base - other) / base * 100.0) if base > 0 else float("nan")


# ----------------------------------------------------------------------------- config
@dataclass
class ExperimentConfig:
    leads: tuple[int, ...] = LEADS
    train_frac: float = 0.6
    val_frac: float = 0.2
    ridge_alphas: tuple[float, ...] = (0.01, 0.1, 1.0, 10.0, 100.0, 1000.0)
    rf_grid: tuple[dict, ...] = (
        {"max_depth": 6, "min_samples_leaf": 10},
        {"max_depth": 6, "min_samples_leaf": 30},
        {"max_depth": 12, "min_samples_leaf": 10},
        {"max_depth": 12, "min_samples_leaf": 30},
    )
    rf_n_estimators: int = 120
    gb_grid: tuple[dict, ...] = ({"max_depth": 3, "learning_rate": 0.05}, {"max_depth": 5, "learning_rate": 0.05})
    gb_min_train_origins: int = 1500
    rolling_initial_frac: float = 0.4
    rolling_block_h: int = 168
    min_improvement_pct: float = 5.0
    min_fold_win_fraction: float = 0.6
    max_lead_degradation_pct: float = 2.0
    bootstrap_n: int = 1000
    bootstrap_block: int = 24
    plot_leads: tuple[int, ...] = (1, 6)
    seed: int = 42

    def to_dict(self) -> dict:
        d = self.__dict__.copy()
        d["leads"] = list(self.leads)
        return d


# ----------------------------------------------------------------------------- helpers
def _build_model(name: str, params: dict, cfg: ExperimentConfig):
    if name == "persistence":
        return PersistenceModel()
    if name == "ridge":
        return make_ridge(params["alpha"])
    if name == "random_forest":
        return make_random_forest(params["max_depth"], params["min_samples_leaf"], cfg.rf_n_estimators, cfg.seed)
    if name == "gradient_boosting":
        return make_gradient_boosting(params["max_depth"], params["learning_rate"], cfg.seed)
    raise ValueError(f"unknown model {name}")


def _fit_predict(name: str, params: dict, cfg: ExperimentConfig, rows: pd.DataFrame, tr: np.ndarray, ev: np.ndarray) -> np.ndarray:
    model = _build_model(name, params, cfg)
    # Omit features that are entirely unavailable in this training fold (e.g. weather
    # is not part of the CPCB pollutant-only extract). Never replace them with fake zeros.
    feature_cols = [c for c in FEATURE_COLUMNS if rows.iloc[tr][c].notna().any()]
    if not feature_cols:
        raise ValueError("No usable forecasting features remain in this training fold")
    Xtr, ytr = rows.iloc[tr][feature_cols], rows.iloc[tr]["target"].to_numpy()
    model.fit(Xtr, ytr)
    return np.asarray(model.predict(rows.iloc[ev][feature_cols]), float)


def _model_config(name: str, params: dict, cfg: ExperimentConfig) -> dict:
    if name == "persistence":
        return PersistenceModel().get_config()
    if name == "ridge":
        return ridge_config(params["alpha"])
    if name == "random_forest":
        return rf_config(params["max_depth"], params["min_samples_leaf"], cfg.rf_n_estimators, cfg.seed)
    return gb_config(params["max_depth"], params["learning_rate"], cfg.seed)


def _select_hyperparams(name: str, grid: list[dict], cfg: ExperimentConfig, rows: pd.DataFrame, split: ChronologicalSplit):
    y_val = rows.iloc[split.val_idx]["target"].to_numpy()
    scored = []
    for params in grid:
        pred = _fit_predict(name, params, cfg, rows, split.train_idx, split.val_idx)
        scored.append({"params": params, **_metrics(y_val, pred)})
    best = min(scored, key=lambda s: s["mae_ug_m3"])
    return best["params"], scored


def _rolling_origin(rows: pd.DataFrame, split: ChronologicalSplit, cfg: ExperimentConfig, chosen: dict[str, dict]) -> list[dict]:
    dev_origins = np.sort(rows.loc[rows["origin_time"] < split.test_start, "origin_time"].unique())
    start_i = int(len(dev_origins) * cfg.rolling_initial_frac)
    folds, fold_no = [], 0
    o, t = rows["origin_time"], rows["target_time"]
    i = start_i
    while i < len(dev_origins):
        f_start = pd.Timestamp(dev_origins[i])
        f_end = pd.Timestamp(dev_origins[min(i + cfg.rolling_block_h, len(dev_origins) - 1)])
        last = i + cfg.rolling_block_h >= len(dev_origins) - 1
        tr = np.flatnonzero((t < f_start).to_numpy())
        ev_mask = (o >= f_start) & (t < split.test_start) & ((o <= f_end) if last else (o < f_end))
        ev = np.flatnonzero(ev_mask.to_numpy())
        if len(tr) > 200 and len(ev) > 20:
            y = rows.iloc[ev]["target"].to_numpy()
            fold = {"fold": fold_no, "eval_start": str(f_start), "eval_end": str(f_end), "n_train_rows": int(len(tr)), "n_eval_rows": int(len(ev)), "metrics": {}}
            for name, params in chosen.items():
                pred = _fit_predict(name, params, cfg, rows, tr, ev)
                fold["metrics"][name] = _metrics(y, pred)
            folds.append(fold)
            fold_no += 1
        i += cfg.rolling_block_h
    return folds


def _block_bootstrap_ci(diff_by_origin: np.ndarray, n: int, block: int, seed: int) -> dict:
    """95% CI of the mean MAE improvement (persistence_abs_err - model_abs_err), resampling contiguous blocks."""
    rng = np.random.default_rng(seed)
    m = len(diff_by_origin)
    if m < block * 2:
        block = max(1, m // 4)
    n_blocks = int(np.ceil(m / block))
    starts_max = m - block
    means = np.empty(n)
    for b in range(n):
        starts = rng.integers(0, starts_max + 1, size=n_blocks)
        sample = np.concatenate([diff_by_origin[s : s + block] for s in starts])[:m]
        means[b] = sample.mean()
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {"mean_mae_gain_ug_m3": round(float(diff_by_origin.mean()), 4), "ci95_low": round(float(lo), 4), "ci95_high": round(float(hi), 4), "block_len_origins": block, "n_resamples": n}


# ----------------------------------------------------------------------------- main entry point
def run_experiment(df: pd.DataFrame, config: ExperimentConfig | None = None) -> dict[str, Any]:
    cfg = config or ExperimentConfig()
    timing = audit_feature_timing()
    rows, audit = build_supervised(df, cfg.leads)
    split = chronological_split(rows, cfg.train_frac, cfg.val_frac)
    n_train_origins = int(rows.iloc[split.train_idx]["origin_time"].nunique())

    data_kind = str(df["data_kind"].iloc[0]) if "data_kind" in df.columns else "unspecified"
    source = str(df["source"].iloc[0]) if "source" in df.columns else "unspecified"

    grids: dict[str, list[dict]] = {
        "ridge": [{"alpha": a} for a in cfg.ridge_alphas],
        "random_forest": list(cfg.rf_grid),
    }
    skipped: dict[str, str] = {}
    if n_train_origins >= cfg.gb_min_train_origins:
        grids["gradient_boosting"] = list(cfg.gb_grid)
    else:
        skipped["gradient_boosting"] = (
            f"skipped: only {n_train_origins} training origins (< {cfg.gb_min_train_origins} required). "
            "Boosted trees overfit short series; Open-Meteo past_days caps history at 92 days."
        )

    # 2. hyper-parameter selection on validation only
    chosen: dict[str, dict] = {"persistence": {}}
    selection: dict[str, list] = {}
    for name, grid in grids.items():
        best, scored = _select_hyperparams(name, grid, cfg, rows, split)
        chosen[name] = best
        selection[name] = scored
        log.info("selected %s %s", name, best)

    # 3. rolling-origin on the development period
    folds = _rolling_origin(rows, split, cfg, chosen)

    # 4. final refit on train+val, evaluate once on test
    dev_idx = np.flatnonzero((rows["target_time"] < split.test_start).to_numpy())
    test_idx = split.test_idx
    test_rows = rows.iloc[test_idx].reset_index(drop=True)
    y_test = test_rows["target"].to_numpy()
    preds: dict[str, np.ndarray] = {}
    for name, params in chosen.items():
        preds[name] = _fit_predict(name, params, cfg, rows, dev_idx, test_idx)

    models_out: dict[str, Any] = {}
    base_mae = mae(y_test, preds["persistence"])
    base_rmse = rmse(y_test, preds["persistence"])
    for name, p in preds.items():
        per_lead = {}
        for h in cfg.leads:
            m = (test_rows["lead_time_h"] == h).to_numpy()
            if m.any():
                per_lead[str(h)] = _metrics(y_test[m], p[m])
        overall = _metrics(y_test, p)
        fold_vals = [f["metrics"][name]["mae_ug_m3"] for f in folds]
        models_out[name] = {
            "config": _model_config(name, chosen[name], cfg),
            "test": overall,
            "test_per_lead": per_lead,
            "improvement_vs_persistence_mae_pct": round(_improvement_pct(base_mae, overall["mae_ug_m3"]), 3),
            "improvement_vs_persistence_rmse_pct": round(_improvement_pct(base_rmse, overall["rmse_ug_m3"]), 3),
            "rolling_origin_mean_mae_ug_m3": round(float(np.mean(fold_vals)), 4) if fold_vals else None,
            "validation_search": selection.get(name),
        }

    # 5. bootstrap + 6. decision
    decision: dict[str, Any] = {"promoted_model": None, "production_option": "provider_forecast", "criteria": {
        "min_improvement_pct_mae": cfg.min_improvement_pct,
        "ci95_lower_bound_must_exceed_zero": True,
        "min_fold_win_fraction": cfg.min_fold_win_fraction,
        "max_lead_degradation_pct": cfg.max_lead_degradation_pct,
    }, "candidates": {}, "rationale": []}
    bootstrap: dict[str, dict] = {}
    base_abs = np.abs(y_test - preds["persistence"])
    order = test_rows["origin_time"].to_numpy()
    for name in [n for n in preds if n != "persistence"]:
        diff = base_abs - np.abs(y_test - preds[name])
        by_origin = pd.Series(diff).groupby(order).mean().sort_index().to_numpy()
        ci = _block_bootstrap_ci(by_origin, cfg.bootstrap_n, cfg.bootstrap_block, cfg.seed)
        bootstrap[name] = ci
        wins = [f["metrics"][name]["mae_ug_m3"] < f["metrics"]["persistence"]["mae_ug_m3"] for f in folds]
        win_frac = float(np.mean(wins)) if wins else 0.0
        reasons, ok = [], True
        imp = models_out[name]["improvement_vs_persistence_mae_pct"]
        if not imp >= cfg.min_improvement_pct:
            ok = False
            reasons.append(f"test MAE improvement {imp:.2f}% < required {cfg.min_improvement_pct}%")
        if not ci["ci95_low"] > 0:
            ok = False
            reasons.append(f"bootstrap 95% CI of MAE gain includes zero ([{ci['ci95_low']}, {ci['ci95_high']}] ug/m3)")
        if win_frac < cfg.min_fold_win_fraction:
            ok = False
            reasons.append(f"beat persistence in {win_frac:.0%} of rolling folds (< {cfg.min_fold_win_fraction:.0%})")
        worst = None
        for h, mm in models_out[name]["test_per_lead"].items():
            pb = models_out["persistence"]["test_per_lead"][h]["mae_ug_m3"]
            deg = (mm["mae_ug_m3"] - pb) / pb * 100 if pb > 0 else 0.0
            worst = deg if worst is None else max(worst, deg)
        if worst is not None and worst > cfg.max_lead_degradation_pct:
            ok = False
            reasons.append(f"degrades at some lead time by {worst:.2f}% (> {cfg.max_lead_degradation_pct}%)")
        decision["candidates"][name] = {"passes": ok, "fold_win_fraction": round(win_frac, 3), "worst_lead_degradation_pct": None if worst is None else round(worst, 3), "failed_criteria": reasons}
    passing = [n for n, c in decision["candidates"].items() if c["passes"]]
    if passing:
        best = min(passing, key=lambda n: models_out[n]["test"]["mae_ug_m3"])
        decision["promoted_model"] = best
        decision["production_option"] = best
        decision["rationale"].append(f"{best} met every pre-declared criterion against persistence on this dataset.")
    else:
        decision["rationale"].append("No trained model met every pre-declared criterion; the provider forecast stays in production.")
    if data_kind == "synthetic":
        decision["rationale"].append("DATA IS SYNTHETIC: this outcome demonstrates the pipeline only and says nothing about real-world skill.")
    elif data_kind == "observed_cpcb":
        decision["rationale"].append("Targets are observed CPCB CAAQM monitoring readings as published; values may be preliminary/unvalidated, and this is a chronological within-station backtest, not roadside ground truth.")
        decision["rationale"].append("Weather features were unavailable in this CPCB extract and remain missing; model skill therefore relies on PM2.5 history and time features unless separately verified, time-aligned weather is joined.")
    else:
        decision["rationale"].append("Targets are archived provider forecast values, not independent ground truth; skill is relative to persistence of that same product.")

    # chart-ready series (first anchor only, selected leads)
    first_anchor = test_rows["anchor_id"].iloc[0]
    series: dict[str, Any] = {}
    for h in cfg.plot_leads:
        m = ((test_rows["lead_time_h"] == h) & (test_rows["anchor_id"] == first_anchor)).to_numpy()
        if not m.any():
            continue
        series[str(h)] = {
            "target_time": [str(x) for x in test_rows.loc[m, "target_time"]],
            "actual": [round(float(v), 3) for v in y_test[m]],
            **{n: [round(float(v), 3) for v in p[m]] for n, p in preds.items()},
        }

    return {
        "meta": {
            "title": "PM2.5 forecasting experiment",
            "data_kind": data_kind,
            "source": source,
            "target_definition": (
                "PM2.5 monitoring observation at origin_time + lead hours (CPCB CAAQM as published; may be preliminary/unvalidated)"
                if data_kind == "observed_cpcb"
                else "pm2_5_ug_m3 at origin_time + lead hours (archived provider values; NOT independent ground truth)"
            ),
            "units": "ug/m3",
            "features": [c for c in FEATURE_COLUMNS if rows.iloc[dev_idx][c].notna().any()],
            "feature_availability_offset_h": timing,
            "config": cfg.to_dict(),
            "n_train_origins": n_train_origins,
            "skipped_models": skipped,
        },
        "data_audit": audit.to_dict(),
        "split": split.describe(rows),
        "models": models_out,
        "rolling_origin": {"protocol": "expanding window, refit per fold, hyper-parameters fixed from validation", "folds": folds},
        "bootstrap_mae_gain_vs_persistence": bootstrap,
        "decision": decision,
        "chart_series": series,
    }
