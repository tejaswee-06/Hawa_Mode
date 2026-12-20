from __future__ import annotations

import numpy as np
import pandas as pd


class PersistenceModel:
    """Baseline: the value at forecast time t is the forecast for every lead (t+h). Mandatory yardstick."""

    name = "persistence"

    def get_config(self) -> dict:
        return {"rule": "y_hat(t+h) = pm25(t)", "trainable": False}

    def fit(self, X: pd.DataFrame, y=None) -> "PersistenceModel":
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return X["pm25_t0"].to_numpy(dtype=float)
