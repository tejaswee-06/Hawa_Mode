from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import mean_absolute_error, mean_squared_error

from backend.intelligence.forecasting.dataset import FEATURE_COLUMNS, build_supervised, generate_synthetic_series, normalize_frame
from backend.intelligence.forecasting.evaluation import ExperimentConfig, mae, rmse, run_experiment
from backend.intelligence.forecasting.open_meteo import normalize_payloads
from backend.intelligence.forecasting.persistence import PersistenceModel
from backend.intelligence.forecasting.ridge import make_ridge
from backend.intelligence.forecasting.gradient_boosting import make_gradient_boosting
from backend.intelligence.forecasting.validation import LeakageError, ChronologicalSplit, assert_split_integrity, audit_feature_timing, chronological_split


def _tiny_df(n=60, anchor="A"):
    t = pd.date_range("2026-01-01", periods=n, freq="1h", tz="UTC")
    return pd.DataFrame({"valid_time": t, "anchor_id": anchor, "pm2_5_ug_m3": np.arange(n, dtype=float) + 10, "temperature_2m": 25.0,
                         "relative_humidity_2m": 60.0, "wind_speed_10m": 5.0, "wind_direction_10m": 90.0, "pressure_msl": 1008.0})


@pytest.fixture(scope="module")
def experiment():
    df = generate_synthetic_series(days=45, seed=3)
    cfg = ExperimentConfig(seed=3, rf_n_estimators=30, rf_grid=({"max_depth": 6, "min_samples_leaf": 20},), bootstrap_n=100)
    return df, cfg, run_experiment(df, cfg)


# ---------------------------------------------------------------- metrics
def test_mae_rmse_hand_values_and_sklearn_agreement():
    y, p = np.array([10.0, 20.0, 30.0]), np.array([12.0, 18.0, 33.0])
    assert mae(y, p) == pytest.approx((2 + 2 + 3) / 3)
    assert rmse(y, p) == pytest.approx(np.sqrt((4 + 4 + 9) / 3))
    rng = np.random.default_rng(0)
    a, b = rng.uniform(5, 90, 200), rng.uniform(5, 90, 200)
    assert mae(a, b) == pytest.approx(mean_absolute_error(a, b))
    assert rmse(a, b) == pytest.approx(np.sqrt(mean_squared_error(a, b)))


def test_metrics_reject_bad_shapes():
    with pytest.raises(ValueError):
        mae([1, 2], [1])
    with pytest.raises(ValueError):
        rmse([], [])


# ---------------------------------------------------------------- features / leakage
def test_lag_features_are_time_based_and_correct():
    rows, _ = build_supervised(_tiny_df(), leads=(1,))
    r = rows[rows["origin_time"] == pd.Timestamp("2026-01-01 10:00", tz="UTC")].iloc[0]
    # pm25(t) = 10 + hour index; origin is index 10 -> 20
    assert r["pm25_t0"] == 20 and r["pm25_lag1"] == 19 and r["pm25_lag2"] == 18 and r["pm25_lag3"] == 17 and r["pm25_lag6"] == 14
    assert r["target"] == 21 and r["lead_time_h"] == 1


def test_gaps_create_nan_lags_not_shifted_rows():
    df = _tiny_df().drop(index=[20, 21])  # two missing hours
    rows, audit = build_supervised(df, leads=(1,))
    assert audit.n_hourly_grid_rows == 60 and audit.n_missing_pm25 == 2
    r = rows[rows["origin_time"] == pd.Timestamp("2026-01-01 22:00", tz="UTC")].iloc[0]
    assert np.isnan(r["pm25_lag1"]) and np.isnan(r["pm25_lag2"]) and r["pm25_lag3"] == 10 + 19


def test_features_never_use_future_values():
    df = _tiny_df()
    base, _ = build_supervised(df, leads=(3,))
    t_cut = pd.Timestamp("2026-01-01 30:00".replace("30:00", "06:00"), tz="UTC") + pd.Timedelta(hours=24)
    perturbed = df.copy()
    perturbed.loc[perturbed["valid_time"] > t_cut, ["pm2_5_ug_m3", "temperature_2m", "wind_speed_10m"]] = 999.0
    pert, _ = build_supervised(perturbed, leads=(3,))
    early = base["origin_time"] <= t_cut
    a = base.loc[early, FEATURE_COLUMNS].reset_index(drop=True)
    b = pert.loc[pert["origin_time"] <= t_cut, FEATURE_COLUMNS].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)  # corrupting the future leaves past-origin features untouched


def test_feature_timing_audit_passes_and_detects_future_feature(monkeypatch):
    assert all(v <= 0 for v in audit_feature_timing().values())
    from backend.intelligence.forecasting import dataset, validation
    bad = dict(dataset.FEATURE_AVAILABILITY_OFFSET_H, pm25_t0=2)
    monkeypatch.setattr(validation, "FEATURE_AVAILABILITY_OFFSET_H", bad)
    with pytest.raises(LeakageError):
        validation.audit_feature_timing()


def test_negative_pm25_becomes_missing_and_duplicates_dropped():
    df = _tiny_df()
    df.loc[5, "pm2_5_ug_m3"] = -3.0
    df = pd.concat([df, df.iloc[[7]]], ignore_index=True)
    _, audit = build_supervised(df, leads=(1,))
    assert audit.n_negative_pm25_set_missing == 1 and audit.n_duplicate_timestamps_dropped == 1


def test_naive_timestamps_are_localised_explicitly_to_ist():
    df = _tiny_df()
    df["valid_time"] = df["valid_time"].dt.tz_localize(None)
    out = normalize_frame(df)
    assert str(out["valid_time"].dt.tz) == "UTC"
    assert out["valid_time"].iloc[0] == pd.Timestamp("2025-12-31 18:30", tz="UTC")  # 00:00 IST


# ---------------------------------------------------------------- splits
def test_chronological_split_order_purge_and_no_overlap(experiment):
    df, cfg, _ = experiment
    rows, _ = build_supervised(df)
    s = chronological_split(rows)
    tr, va, te = (rows.iloc[i] for i in (s.train_idx, s.val_idx, s.test_idx))
    assert tr["target_time"].max() < va["origin_time"].min()
    assert va["target_time"].max() < te["origin_time"].min()
    assert tr["origin_time"].max() < va["origin_time"].min() < te["origin_time"].min()
    assert len(set(s.train_idx) | set(s.val_idx) | set(s.test_idx)) == len(s.train_idx) + len(s.val_idx) + len(s.test_idx)
    # rows are time-ordered, i.e. the split indices were not shuffled
    assert rows["origin_time"].is_monotonic_increasing


def test_split_integrity_check_catches_overlap():
    rows, _ = build_supervised(generate_synthetic_series(days=20, seed=1))
    s = chronological_split(rows)
    bad = ChronologicalSplit(np.concatenate([s.train_idx, s.val_idx[:5]]), s.val_idx, s.test_idx, s.val_start, s.test_start)
    with pytest.raises(LeakageError):
        assert_split_integrity(rows, bad)


def test_split_rejects_tiny_or_bad_fractions():
    rows, _ = build_supervised(_tiny_df(30), leads=(1,))
    with pytest.raises(ValueError):
        chronological_split(rows)
    rows, _ = build_supervised(generate_synthetic_series(days=20), leads=(1,))
    with pytest.raises(ValueError):
        chronological_split(rows, 0.9, 0.2)


def test_imputer_is_fitted_on_training_rows_only():
    rows, _ = build_supervised(generate_synthetic_series(days=30, seed=5))
    s = chronological_split(rows)
    X, y = rows.iloc[s.train_idx][FEATURE_COLUMNS], rows.iloc[s.train_idx]["target"]
    m = make_ridge(1.0).fit(X, y)
    stats = m.named_steps["impute"].statistics_
    assert np.allclose(stats, X.median().to_numpy(), equal_nan=True)
    assert not np.allclose(stats, rows[FEATURE_COLUMNS].median().to_numpy())  # differs from global median => no peeking


# ---------------------------------------------------------------- models / experiment
def test_persistence_predicts_latest_value():
    rows, _ = build_supervised(_tiny_df(), leads=(2,))
    assert np.array_equal(PersistenceModel().predict(rows[FEATURE_COLUMNS]), rows["pm25_t0"].to_numpy())


def test_gradient_boosting_factory_fits_with_nans():
    rows, _ = build_supervised(generate_synthetic_series(days=20, seed=2))
    m = make_gradient_boosting().fit(rows[FEATURE_COLUMNS], rows["target"])
    assert np.isfinite(m.predict(rows[FEATURE_COLUMNS])).all()


def test_experiment_structure_and_provenance(experiment):
    _, cfg, rep = experiment
    assert rep["meta"]["data_kind"] == "synthetic" and rep["meta"]["units"] == "ug/m3"
    assert set(rep["models"]) == {"persistence", "ridge", "random_forest"}
    assert "gradient_boosting" in rep["meta"]["skipped_models"]  # justified by data volume
    assert len(rep["rolling_origin"]["folds"]) >= 2
    for m in rep["models"].values():
        assert m["test"]["mae_ug_m3"] > 0 and m["test"]["rmse_ug_m3"] >= m["test"]["mae_ug_m3"]
        assert m["config"]
    assert rep["decision"]["production_option"] in {"provider_forecast", "ridge", "random_forest"}
    assert any("SYNTHETIC" in r for r in rep["decision"]["rationale"])


def test_all_models_scored_on_identical_rows(experiment):
    _, _, rep = experiment
    ns = {m["test"]["n"] for m in rep["models"].values()}
    assert len(ns) == 1


def test_no_promotion_keeps_provider_forecast(experiment):
    _, _, rep = experiment
    if rep["decision"]["promoted_model"] is None:
        assert rep["decision"]["production_option"] == "provider_forecast"
        assert all(not c["passes"] for c in rep["decision"]["candidates"].values())


def test_promotion_happens_only_when_all_gates_pass():
    df = generate_synthetic_series(days=45, seed=3)
    relaxed = ExperimentConfig(seed=3, rf_n_estimators=30, rf_grid=({"max_depth": 6, "min_samples_leaf": 20},), bootstrap_n=100,
                               min_improvement_pct=-1000.0, min_fold_win_fraction=0.0, max_lead_degradation_pct=1e6)
    rep = run_experiment(df, relaxed)
    passing = [n for n, c in rep["decision"]["candidates"].items() if c["passes"]]
    assert passing, "relaxed gates should let at least the CI-positive model through"
    assert rep["decision"]["promoted_model"] in passing
    strict = ExperimentConfig(seed=3, rf_n_estimators=30, rf_grid=({"max_depth": 6, "min_samples_leaf": 20},), bootstrap_n=100, min_improvement_pct=99.0)
    assert run_experiment(df, strict)["decision"]["promoted_model"] is None


def test_experiment_is_reproducible():
    df = generate_synthetic_series(days=35, seed=9)
    cfg = ExperimentConfig(seed=9, rf_n_estimators=20, rf_grid=({"max_depth": 5, "min_samples_leaf": 20},), bootstrap_n=50)
    a, b = run_experiment(df, cfg), run_experiment(df, cfg)
    assert {k: v["test"] for k, v in a["models"].items()} == {k: v["test"] for k, v in b["models"].items()}


def test_missing_values_are_reported_not_zero_filled():
    df = generate_synthetic_series(days=20, seed=4)
    rows, audit = build_supervised(df)
    assert audit.n_missing_pm25 > 0 and audit.n_dropped_missing_target > 0
    assert (rows["target"] > 0).all()  # no zero-filled targets sneaked in
    assert rows["pm25_t0"].notna().all()


# ---------------------------------------------------------------- open-meteo normalizer (hand-built payload in the documented shape)
def test_open_meteo_normalizer_converts_local_time_and_keeps_nulls():
    aq = {"latitude": 19.0, "longitude": 72.75, "utc_offset_seconds": 19800, "hourly": {"time": ["2026-12-20T00:00", "2026-12-20T01:00", "2026-12-20T02:00"], "pm2_5": [41.2, None, -1.0]}}
    wx = {"utc_offset_seconds": 19800, "hourly": {"time": ["2026-12-20T00:00", "2026-12-20T01:00", "2026-12-20T02:00"], "temperature_2m": [24.0, 23.5, None], "relative_humidity_2m": [60, 61, 62], "wind_speed_10m": [5, 6, 7], "wind_direction_10m": [90, 95, 100], "pressure_msl": [1010, 1010, 1009]}}
    df = normalize_payloads(aq, wx, "A01", datetime(2026, 12, 20, tzinfo=timezone.utc))
    assert df["valid_time"].iloc[0] == pd.Timestamp("2026-12-19 18:30", tz="UTC")
    assert df["pm2_5_ug_m3"].iloc[0] == 41.2 and np.isnan(df["pm2_5_ug_m3"].iloc[1]) and np.isnan(df["pm2_5_ug_m3"].iloc[2])
    assert list(df["quality_flag"]) == ["valid", "missing", "missing"]
    assert (df["data_kind"] == "provider_archived_forecast").all()
    with pytest.raises(ValueError):
        normalize_payloads({}, wx, "A01", datetime.now(timezone.utc))
