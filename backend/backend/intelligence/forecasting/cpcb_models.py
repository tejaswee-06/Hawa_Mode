"""Bounded model zoo for the real-CPCB PM2.5 forecaster.

All learned models predict the *residual* y(t+h) - y(t) and the forecast is y(t) + residual (clipped at 0).
A "spec" is a plain dict of fitted scikit-learn estimators + a few flags, so the saved artifact needs no
custom classes: {"kind", "models": {h: estimator} | {0: pooled_estimator}, "pooled", "use_station"}.

Search space is deliberately small and fixed (see CONFIG_* below) - nothing here is an open-ended search.
"""
from __future__ import annotations

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .cpcb_features import FEATURE_NAMES, LEADS, NUMERIC_FEATURES

N_NUM = len(NUMERIC_FEATURES)          # station_code is the last column (index N_NUM)
STATION_COL = len(FEATURE_NAMES) - 1

# ------------------------------------------------------------------ bounded search spaces
RIDGE_ALPHAS = (0.1, 10.0, 100.0, 1000.0)
HGB_CONFIGS: dict[str, dict] = {
    "hgb_l2_fast":  {"loss": "squared_error",  "learning_rate": 0.10, "max_iter": 150, "max_leaf_nodes": 31, "min_samples_leaf": 200, "l2_regularization": 1.0},
    "hgb_l1_fast":  {"loss": "absolute_error", "learning_rate": 0.10, "max_iter": 150, "max_leaf_nodes": 31, "min_samples_leaf": 200, "l2_regularization": 1.0},
    "hgb_l2_deep":  {"loss": "squared_error",  "learning_rate": 0.06, "max_iter": 300, "max_leaf_nodes": 63, "min_samples_leaf": 300, "l2_regularization": 5.0},
}
HGB_POOLED_CONFIG = {"loss": "squared_error", "learning_rate": 0.08, "max_iter": 250, "max_leaf_nodes": 63, "min_samples_leaf": 300, "l2_regularization": 3.0}
RF_CONFIG = {"n_estimators": 60, "max_depth": 14, "min_samples_leaf": 40, "max_features": 0.5, "train_stride": 6}


# ------------------------------------------------------------------ factories
def make_ridge(alpha: float, n_stations: int, use_station: bool = True):
    num = Pipeline([("imp", SimpleImputer(strategy="median", add_indicator=True)), ("sc", StandardScaler())])
    parts = [("num", num, list(range(N_NUM)))]
    if use_station:
        parts.append(("stn", OneHotEncoder(categories=[list(range(n_stations))], handle_unknown="ignore", sparse_output=False, dtype=np.float32), [STATION_COL]))
    return Pipeline([("prep", ColumnTransformer(parts, sparse_threshold=0.0)), ("ridge", Ridge(alpha=alpha))])


def make_hgb(cfg: dict, use_station: bool = True, extra_cols: int = 0, seed: int = 0):
    kw = {k: v for k, v in cfg.items()}
    cat = [STATION_COL] if use_station else None
    return HistGradientBoostingRegressor(categorical_features=cat, early_stopping=False, random_state=seed, **kw)


def make_rf(cfg: dict, seed: int = 0):
    kw = {k: v for k, v in cfg.items() if k != "train_stride"}
    return Pipeline([("imp", SimpleImputer(strategy="constant", fill_value=-1.0)), ("rf", RandomForestRegressor(n_jobs=-1, random_state=seed, **kw))])


# ------------------------------------------------------------------ fitting
def _xy(X: np.ndarray, Y: np.ndarray, idx: np.ndarray, j: int):
    """Rows of `idx` whose horizon-j target is observed; residual target."""
    ok = idx[np.isfinite(Y[idx, j])]
    return X[ok], (Y[ok, j] - X[ok, 0]).astype(np.float32)


def _cols(X: np.ndarray, use_station: bool) -> np.ndarray:
    return X if use_station else X[:, :STATION_COL]


def fit_horizon_model(kind: str, cfg: dict, n_stations: int, X: np.ndarray, Y: np.ndarray, idx: np.ndarray, j: int,
                      use_station: bool = True, seed: int = 0):
    """Fit ONE per-horizon residual model (j = index into LEADS)."""
    if kind == "rf" and cfg.get("train_stride", 1) > 1:
        idx = idx[:: cfg["train_stride"]]
    Xj, yj = _xy(X, Y, idx, j)
    Xj = _cols(Xj, use_station)
    if kind == "ridge":
        est = make_ridge(cfg["alpha"], n_stations, use_station)
    elif kind == "hgb":
        est = make_hgb(cfg, use_station, seed=seed)
    elif kind == "rf":
        est = make_rf(cfg, seed=seed)
    else:
        raise ValueError(f"unknown model kind {kind!r}")
    return est.fit(Xj, yj), len(yj)


def _pooled_matrix(X: np.ndarray, Y: np.ndarray, idx: np.ndarray, stride: int):
    idx = idx[::stride]
    xs, ys = [], []
    for j, h in enumerate(LEADS):
        Xj, yj = _xy(X, Y, idx, j)
        xs.append(np.concatenate([Xj, np.full((len(Xj), 1), h, dtype=np.float32)], axis=1))
        ys.append(yj)
    return np.concatenate(xs), np.concatenate(ys)


def fit_pooled_hgb(cfg: dict, X: np.ndarray, Y: np.ndarray, idx: np.ndarray, stride: int = 2, seed: int = 0):
    """One model for all six horizons (lead time is an input feature)."""
    Xp, yp = _pooled_matrix(X, Y, idx, stride)
    est = make_hgb(cfg, use_station=True, seed=seed)
    return est.fit(Xp, yp), len(yp)


# ------------------------------------------------------------------ prediction
def predict_spec(spec: dict, X: np.ndarray, leads: tuple[int, ...] = LEADS) -> np.ndarray:
    """Absolute PM2.5 forecasts, shape [n, len(leads)], clipped at 0. X columns follow FEATURE_NAMES."""
    n = X.shape[0]
    out = np.empty((n, len(leads)), dtype=np.float32)
    use_station = spec.get("use_station", True)
    for j, h in enumerate(leads):
        if spec["pooled"]:
            Xh = np.concatenate([X, np.full((n, 1), h, dtype=np.float32)], axis=1)
            resid = spec["models"][0].predict(Xh)
        else:
            resid = spec["models"][h].predict(_cols(X, use_station))
        out[:, j] = np.maximum(X[:, 0] + resid, 0.0)
    return out


def persistence_predict(X: np.ndarray, n_leads: int = len(LEADS)) -> np.ndarray:
    return np.repeat(X[:, [0]], n_leads, axis=1).astype(np.float32)
