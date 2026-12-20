from __future__ import annotations

import pandas as pd
import pytest

from backend.intelligence.forecasting.inference import (
    InsufficientHistoryError,
    ModelUnavailableError,
    load_model_bundle,
    model_status,
    normalize_history,
)


def _history(n=40, station="station-a"):
    times = pd.date_range("2026-01-01", periods=n, freq="h", tz="Asia/Kolkata")
    return pd.DataFrame({
        "station_id": [station] * n,
        "valid_time": times,
        "pm2_5_ug_m3": [20.0 + (i % 7) for i in range(n)],
    })


def test_normalize_history_orders_and_keeps_station_identity():
    d = _history()
    d.loc[3, "pm2_5_ug_m3"] = -4
    d = pd.concat([d, d.iloc[[10]]], ignore_index=True)
    out = normalize_history(d, "station-a", ["station-a", "station-b"])
    assert out["valid_time"].is_monotonic_increasing
    assert out["valid_time"].duplicated().sum() == 0
    assert out.loc[out["pm2_5_ug_m3"].isna()].shape[0] == 1
    assert set(out["station_id"]) == {"station-a"}


def test_normalize_history_rejects_unknown_station():
    with pytest.raises(ValueError, match="Unknown station_id"):
        normalize_history(_history(), "not-known", ["station-a"])


def test_normalize_history_requires_24_valid_observations():
    with pytest.raises(InsufficientHistoryError):
        normalize_history(_history(12), "station-a", ["station-a"])


def test_normalize_history_rejects_unparseable_timestamps():
    d = _history()
    d["valid_time"] = d["valid_time"].astype("object")
    d.loc[0, "valid_time"] = "not-a-time"
    with pytest.raises(ValueError, match="unparseable"):
        normalize_history(d, "station-a", ["station-a"])


def test_missing_model_status_is_explicit(tmp_path):
    p = tmp_path / "missing.joblib"
    status = model_status(p)
    assert status["available"] is False
    assert status["status"] == "unavailable"
    with pytest.raises(ModelUnavailableError):
        load_model_bundle(p)



def test_predict_from_history_uses_saved_bundle_and_returns_six_horizons(tmp_path):
    import joblib
    import numpy as np
    from sklearn.dummy import DummyRegressor
    from backend.intelligence.forecasting.cpcb_features import FEATURE_NAMES, LEADS
    from backend.intelligence.forecasting.inference import predict_from_history

    dummy = DummyRegressor(strategy="constant", constant=0.0)
    dummy.fit(np.zeros((2, len(FEATURE_NAMES))), np.zeros(2))
    models = {h: dummy for h in LEADS}
    bundle = {
        "format_version": 1,
        "spec": {"kind": "hist_gradient_boosting", "pooled": False, "use_station": True, "models": models},
        "feature_names": FEATURE_NAMES,
        "leads": list(LEADS),
        "station_to_code": {"station-a": 0},
        "metadata": {
            "model_version": "test-model",
            "model_name": "test",
            "status": "experimental",
            "promoted": False,
            "forecast_horizons_hours": list(LEADS),
        },
    }
    model_path = tmp_path / "test-model.joblib"
    joblib.dump(bundle, model_path)
    d = _history(240)
    result = predict_from_history(d, "station-a", model_path)
    assert result["station_id"] == "station-a"
    assert [x["horizon_hours"] for x in result["forecasts"]] == list(LEADS)
    assert all(x["pm2_5_ug_m3"] == result["current_pm2_5_ug_m3"] for x in result["forecasts"])
    assert result["model"]["promoted"] is False

# The three original API tests targeted Shreya's standalone app; their behaviour is now covered
# against the unified API in test_unified_intelligence.py.
