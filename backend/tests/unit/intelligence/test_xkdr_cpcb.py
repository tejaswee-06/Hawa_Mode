import pandas as pd
import pytest

from backend.intelligence.data_sources.xkdr_cpcb import normalize_measurements, select_corridor_stations


def test_select_corridor_stations_keeps_pm25_capable_nearby_only():
    stations = pd.DataFrame([
        {"station_id": "site_1", "station_name": "Bandra", "latitude": 19.06, "longitude": 72.83, "parameters": '["PM2.5", "PM10"]'},
        {"station_id": "site_2", "station_name": "Far Mumbai", "latitude": 19.10, "longitude": 73.20, "parameters": '["PM2.5"]'},
        {"station_id": "site_3", "station_name": "No PM25", "latitude": 19.11, "longitude": 72.86, "parameters": '["PM10"]'},
    ])
    selected = select_corridor_stations(stations)
    assert selected["station_id"].tolist() == ["site_1"]


def test_normalize_measurements_preserves_observed_values_and_missing_weather():
    raw = pd.DataFrame([
        {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2024-01-01 01:00:00", "value": 42.0},
        {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2024-01-01 01:00:00", "value": 44.0},
        {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2024-01-01 02:00:00", "value": -1.0},
    ])
    stations = pd.DataFrame([
        {"station_id": "site_1", "station_name": "Bandra CPCB", "latitude": 19.06, "longitude": 72.83}
    ])
    out = normalize_measurements(raw, stations)
    assert len(out) == 2
    assert out.loc[0, "pm2_5_ug_m3"] == pytest.approx(43.0)
    assert out.loc[0, "observation_count"] == 2
    assert pd.isna(out.loc[1, "pm2_5_ug_m3"])
    assert out["data_kind"].eq("observed_cpcb").all()
    assert out["source"].eq("xkdr-cpcb-caaqm").all()
    assert out["temperature_2m"].isna().all()
    assert out.loc[0, "valid_time"].endswith("+05:30")


def test_normalize_measurements_converts_mg_m3_to_ug_m3():
    raw = pd.DataFrame([
        {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "mg/m3", "collected_at": "2024-01-01 01:00:00", "value": 0.025},
    ])
    stations = pd.DataFrame([
        {"station_id": "site_1", "station_name": "Bandra CPCB", "latitude": 19.06, "longitude": 72.83}
    ])
    out = normalize_measurements(raw, stations)
    assert out.loc[0, "pm2_5_ug_m3"] == pytest.approx(25.0)


def test_forecaster_uses_available_cpcb_features_without_inventing_weather():
    import numpy as np
    from backend.intelligence.forecasting.dataset import normalize_frame
    from backend.intelligence.forecasting.evaluation import ExperimentConfig, run_experiment

    n = 24 * 100
    frames = []
    for index, station_id in enumerate(("site_1", "site_2")):
        times = pd.date_range("2024-01-01", periods=n, freq="h", tz="Asia/Kolkata")
        values = 45 + index + 7 * np.sin(np.arange(n) * 2 * np.pi / 24)
        frame = pd.DataFrame({
            "valid_time": times.astype(str),
            "anchor_id": station_id,
            "pm2_5_ug_m3": values,
            "temperature_2m": np.nan,
            "relative_humidity_2m": np.nan,
            "wind_speed_10m": np.nan,
            "wind_direction_10m": np.nan,
            "pressure_msl": np.nan,
            "source": "xkdr-cpcb-caaqm",
            "data_kind": "observed_cpcb",
        })
        frames.append(frame)
    data = normalize_frame(pd.concat(frames, ignore_index=True))
    config = ExperimentConfig(
        leads=(1, 2),
        rf_n_estimators=5,
        rf_grid=({"max_depth": 3, "min_samples_leaf": 5},),
        gb_min_train_origins=100000,
        bootstrap_n=30,
        rolling_block_h=168,
    )
    report = run_experiment(data, config)
    assert report["meta"]["data_kind"] == "observed_cpcb"
    assert "pm25_t0" in report["meta"]["features"]
    assert "temperature_2m" not in report["meta"]["features"]
    assert "observation" in report["meta"]["target_definition"].lower()


def test_fetch_mumbai_cpcb_writes_raw_normalized_and_quality_outputs(tmp_path, monkeypatch):
    from backend.intelligence.data_sources import xkdr_cpcb

    calls = []
    stations = pd.DataFrame([
        {
            "station_id": "site_1",
            "station_name": "Bandra CPCB",
            "state_name": "Maharashtra",
            "city_name": "Mumbai",
            "latitude": 19.06,
            "longitude": 72.83,
            "first_seen": "2024-01-01",
            "last_seen": "2024-12-31",
            "parameters": '["PM2.5"]',
        }
    ])
    measurements = pd.DataFrame([
        {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2024-01-01 01:00:00", "value": 35.0},
        {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2024-01-01 02:00:00", "value": 37.0},
    ])

    def fake_request_csv(session, endpoint, params, headers, timeout=90, retries=3):
        calls.append((endpoint, params))
        return stations.copy() if endpoint == "/v1/stations" else measurements.copy()

    monkeypatch.setattr(xkdr_cpcb, "_request_csv", fake_request_csv)
    summary = xkdr_cpcb.fetch_mumbai_cpcb(
        api_key="test_key",
        root=tmp_path,
        start_date="2024-01-01",
        end_date="2024-12-31",
    )
    assert summary["data_kind"] == "observed_cpcb"
    assert summary["stations_selected"] == 1
    assert summary["rows_hourly"] == 2
    assert (tmp_path / "data/cpcb/raw/xkdr_mumbai/stations_corridor_selected.csv").exists()
    assert (tmp_path / "data/cpcb/raw/xkdr_mumbai/pm25_observations_raw.csv").exists()
    normalized_path = tmp_path / "data/cpcb/processed/mumbai_cpcb_pm25_hourly.csv"
    assert normalized_path.exists()
    output = pd.read_csv(normalized_path)
    assert output["data_kind"].eq("observed_cpcb").all()
    assert output["temperature_2m"].isna().all()
    assert len(calls) == 2
