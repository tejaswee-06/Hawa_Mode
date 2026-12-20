from __future__ import annotations

from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def make_ridge(alpha: float = 1.0) -> Pipeline:
    # Imputer + scaler are inside the pipeline, so they are fitted on training rows only (no leakage).
    return Pipeline(
        [
            ("impute", SimpleImputer(strategy="median", add_indicator=True)),
            ("scale", StandardScaler()),
            ("ridge", Ridge(alpha=alpha)),
        ]
    )


def ridge_config(alpha: float) -> dict:
    return {"model": "Ridge", "alpha": alpha, "imputer": "median+missing_indicator (train-fit)", "scaler": "StandardScaler (train-fit)"}
