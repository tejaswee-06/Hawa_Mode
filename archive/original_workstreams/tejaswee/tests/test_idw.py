import math
import pytest

from backend.exposure.idw import estimate_pm25, haversine_m, PollutionDataError


def test_idw_exact_sample_returns_exact_value():
    samples = [{"latitude": 19.0, "longitude": 72.8, "pm2_5": 42.0}]
    result = estimate_pm25(19.0, 72.8, samples)
    assert result["pm2_5"] == 42.0
    assert result["sample_count"] == 1


def test_idw_midpoint_of_equal_distance_samples_is_mean():
    samples = [
        {"latitude": 0.0, "longitude": -0.01, "pm2_5": 20.0},
        {"latitude": 0.0, "longitude": 0.01, "pm2_5": 60.0},
    ]
    result = estimate_pm25(0.0, 0.0, samples, exact_match_tolerance_m=0)
    assert result["pm2_5"] == pytest.approx(40.0)


def test_idw_ignores_invalid_samples_but_requires_one_valid():
    result = estimate_pm25(0, 0, [
        {"latitude": "bad", "longitude": 0, "pm2_5": 10},
        {"latitude": 0, "longitude": 0, "pm2_5": -1},
        {"latitude": 0, "longitude": 0.01, "pm2_5": 33},
    ])
    assert result["sample_count"] == 1
    with pytest.raises(PollutionDataError):
        estimate_pm25(0, 0, [])


def test_haversine_zero_and_known_distance():
    assert haversine_m(19, 72, 19, 72) == 0
    assert 1000 < haversine_m(0, 0, 0, 0.01) < 1120


def test_idw_power_must_be_positive():
    with pytest.raises(ValueError):
        estimate_pm25(0, 0, [{"latitude": 1, "longitude": 1, "pm2_5": 10}], power=0)


def test_idw_colocated_samples_are_averaged_not_input_order_dependent():
    samples = [
        {"latitude": 19.0, "longitude": 72.8, "pm2_5": 20.0},
        {"latitude": 19.0, "longitude": 72.8, "pm2_5": 40.0},
    ]
    result = estimate_pm25(19.0, 72.8, samples)
    assert result["pm2_5"] == pytest.approx(30.0)
