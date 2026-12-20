"""ML evaluation mechanics (chronological split, rolling origin, no leakage, persistence baseline).
Uses SYNTHETIC series ONLY to test the code path; no accuracy claim is made or asserted."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from backend.forecasting.evaluate import (MIN_ROWS, build_hourly_frame, chronological_split, evaluate_horizon,
                                          make_features, rolling_origin_folds, run_evaluation)


def frame(n=900, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-09-01", periods=n, freq="h", tz="UTC")
    t = np.arange(n)
    pm = 50 + 20 * np.sin(2 * np.pi * t / 24) + rng.normal(0, 3, n).cumsum() * 0.1
    return pd.DataFrame({"pm": pm, "temperature_2m": 28 + rng.normal(0, 1, n), "relative_humidity_2m": 70.0,
                         "wind_speed_10m": 10 + rng.normal(0, 1, n), "wind_direction_10m": 270.0,
                         "pressure_msl": 1010.0}, index=idx)


def test_features_use_only_past_values_no_leakage():
    df = frame(200)
    X1, y1 = make_features(df, 3)
    df2 = df.copy()
    cut = df.index[150]
    df2.loc[df2.index > cut, "pm"] = 9999.0       # change the future only
    X2, _ = make_features(df2, 3)
    common = X1.index[X1.index <= cut]
    pd.testing.assert_frame_equal(X1.loc[common], X2.loc[common])
    # target is the value h hours ahead
    t = X1.index[10]
    assert y1.loc[t] == pytest.approx(df["pm"].loc[t + pd.Timedelta(hours=3)])


def test_chronological_split_with_purge_and_rolling_folds():
    sp = chronological_split(1000, horizon=6)
    assert sp["train"][1] <= sp["val"][0] - 6 + 6 and sp["train"][1] == 700 - 6
    assert sp["val"] == (700, 850 - 6) and sp["test"] == (850, 1000)
    for (a0, a1), (b0, b1) in rolling_origin_folds(850, 6):
        assert a0 == 0 and a1 + 6 <= b0 and b0 < b1          # training ends h before validation starts


def test_insufficient_data_is_reported_not_faked():
    X, y = make_features(frame(100), 1)
    out = evaluate_horizon(X, y, 1)
    assert out["status"] == "insufficient_data" and out["required_rows"] == MIN_ROWS


def test_full_evaluation_mechanics_on_synthetic_series():
    X, y = make_features(frame(900), 1)
    out = evaluate_horizon(X, y, 1)
    assert out["status"] == "evaluated" and set(out["test_metrics"]) == {"persistence", "ridge", "random_forest",
                                                                         "gradient_boosting"}
    p = out["test_metrics"]["persistence"]
    te0, te1 = chronological_split(len(y), 1)["test"]
    expected = float(np.mean(np.abs(X["pm_lag0"].to_numpy()[te0:te1] - y.to_numpy()[te0:te1])))
    assert p["mae_ug_m3"] == pytest.approx(expected)
    assert isinstance(out["promoted"], bool) and out["periods"]["train"][1] < out["periods"]["test"][0]


def test_run_evaluation_ignores_synthetic_records():
    from backend.ingestion.synthetic import synthetic_records
    recs = synthetic_records(datetime(2026, 12, 20, tzinfo=timezone.utc), hours_back=10, hours_forward=10)
    out = run_evaluation(recs)
    assert out["status"] == "insufficient_data" and "what_is_needed" in out


def test_build_frame_dedupes_anchors_in_same_cell():
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    recs = []
    for a in ("A01", "A02", "A03"):
        for h in range(30):
            t = base + timedelta(hours=h)
            recs.append({"anchor_id": a, "valid_time_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "retrieved_at": "2026-12-03T00:00:00Z", "pm2_5_ug_m3": 40.0 + h, "quality_flag": "valid",
                         "resolved_latitude": 19.1, "resolved_longitude": 72.8, "source": "open-meteo-cams",
                         "weather": {}})
    df, info = build_hourly_frame(recs)
    assert info["distinct_model_cells"] == 1 and len(df) == 30
