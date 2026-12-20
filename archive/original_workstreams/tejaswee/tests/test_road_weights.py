import pytest

from backend.exposure.road_weights import classify_road, calculate_edge_weights


@pytest.mark.parametrize(
    "highway,multiplier,speed",
    [
        ("trunk", 1.40, 30.0),
        ("primary", 1.40, 30.0),
        ("secondary", 1.15, 24.0),
        ("tertiary", 0.95, 20.0),
        ("residential", 0.75, 16.0),
        ("living_street", 0.75, 16.0),
        ("primary_link", 1.40, 30.0),
        ("tertiary_link", 0.95, 20.0),
    ],
)
def test_road_class_rules(highway, multiplier, speed):
    actual_multiplier, actual_speed, _, _ = classify_road(highway)
    assert actual_multiplier == multiplier
    assert actual_speed == speed


def test_highway_list_prefers_known_class():
    assert classify_road(["unclassified", "primary"])[0] == 1.40


def test_unknown_class_is_explicit_fallback():
    multiplier, speed, category, normalized = classify_road("footway")
    assert (multiplier, speed, category, normalized) == (1.0, 18.0, "fallback", "footway")


def test_edge_weights_units_and_values():
    result = calculate_edge_weights({"length_m": 1000, "highway": "primary"}, 40)
    assert result["pm25_edge"] == pytest.approx(56.0)
    assert result["travel_time_s"] == pytest.approx(120.0)
    assert result["exposure_cost"] == pytest.approx(112.0)


def test_invalid_edge_length_fails():
    with pytest.raises(ValueError):
        calculate_edge_weights({"length_m": 0, "highway": "primary"}, 20)
