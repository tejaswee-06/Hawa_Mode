from __future__ import annotations

from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline


def make_random_forest(
    max_depth: int = 8, min_samples_leaf: int = 10, n_estimators: int = 120, seed: int = 42
) -> Pipeline:
    return Pipeline(
        [
            ("impute", SimpleImputer(strategy="median", add_indicator=True)),
            (
                "rf",
                RandomForestRegressor(
                    n_estimators=n_estimators,
                    max_depth=max_depth,
                    min_samples_leaf=min_samples_leaf,
                    max_features=0.6,
                    random_state=seed,
                    n_jobs=1,
                ),
            ),
        ]
    )


def rf_config(max_depth: int, min_samples_leaf: int, n_estimators: int, seed: int) -> dict:
    return {
        "model": "RandomForestRegressor",
        "max_depth": max_depth,
        "min_samples_leaf": min_samples_leaf,
        "n_estimators": n_estimators,
        "max_features": 0.6,
        "random_state": seed,
    }
