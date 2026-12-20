from __future__ import annotations

from sklearn.ensemble import HistGradientBoostingRegressor


def make_gradient_boosting(max_depth: int = 3, learning_rate: float = 0.05, seed: int = 42) -> HistGradientBoostingRegressor:
    # HistGradientBoosting handles NaN natively (no leakage-prone imputation needed).
    return HistGradientBoostingRegressor(
        max_depth=max_depth,
        learning_rate=learning_rate,
        max_iter=250,
        min_samples_leaf=40,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=seed,
    )


def gb_config(max_depth: int, learning_rate: float, seed: int) -> dict:
    return {"model": "HistGradientBoostingRegressor", "max_depth": max_depth, "learning_rate": learning_rate, "max_iter": 250, "min_samples_leaf": 40, "random_state": seed}
