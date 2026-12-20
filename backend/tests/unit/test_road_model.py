"""Road-class model (masterplan section 8). Intent ported from Tejaswee's test_road_weights.py."""
import json

import pytest

from backend.geospatial.road_model import classify_highway, load_road_model


@pytest.fixture(scope="module")
def model():
    return load_road_model()


@pytest.mark.parametrize("tag,mult,speed", [
    ("trunk", 1.40, 30), ("primary", 1.40, 30), ("primary_link", 1.40, 30), ("motorway", 1.40, 30),
    ("secondary", 1.15, 24), ("secondary_link", 1.15, 24), ("tertiary", 0.95, 20), ("tertiary_link", 0.95, 20),
    ("residential", 0.75, 16), ("living_street", 0.75, 16),
])
def test_masterplan_values(model, tag, mult, speed):
    _, m, s, flags = classify_highway(tag, model)
    assert (m, s) == (mult, speed) and "road_class_fallback" not in flags


def test_unknown_class_is_conservative_never_favourable(model):
    _, m, s, flags = classify_highway("unclassified", model)
    assert m >= 1.40 and s == 16 and "road_class_fallback" in flags
    _, m, s, flags = classify_highway(None, model)
    assert m >= 1.40 and "road_class_fallback" in flags


def test_mixed_tags_resolve_to_highest_multiplier(model):
    for value in (["residential", "primary"], "residential;primary"):
        name, m, _, flags = classify_highway(value, model)
        assert m == 1.40 and "mixed_highway_tags" in flags


def test_favourable_fallback_config_is_rejected(tmp_path):
    cfg = json.loads(open(load_road_model.__defaults__[0], encoding="utf-8").read())
    cfg["fallback"]["multiplier"] = 1.0
    p = tmp_path / "rm.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(ValueError, match="favourable"):
        load_road_model(p)
