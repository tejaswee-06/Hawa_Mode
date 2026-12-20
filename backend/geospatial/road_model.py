"""Road-class model: heuristic PM2.5 multipliers and controlled free-flow speeds.

Single authoritative road model (source: Rahul's `geospatial/road_model.py` +
`data/config/road_model.json`). Tejaswee's hardcoded dictionary in
`exposure/road_weights.py` was retired because its unknown-class fallback
(1.00x) could be favourable relative to arterial roads, which the masterplan
forbids. Values are PROJECT ASSUMPTIONS, not measured emission factors.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import PROJECT_ROOT

DEFAULT_PATH = PROJECT_ROOT / "data" / "config" / "road_model.json"


def load_road_model(path: Path | str = DEFAULT_PATH) -> dict:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    lookup = {}
    for cname, c in cfg["classes"].items():
        for tag in c["highway"]:
            lookup[tag] = (cname, float(c["multiplier"]), float(c["speed_kph"]))
    fb = cfg["fallback"]
    if float(fb["multiplier"]) < max(v[1] for v in lookup.values()):
        raise ValueError("road_model fallback multiplier must not be favourable (must be >= highest class multiplier)")
    return {"lookup": lookup, "fallback": fb, "raw": cfg}


def classify_highway(highway, model: dict) -> tuple[str, float, float, list[str]]:
    """Return (class_name, multiplier, speed_kph, flags).

    List-valued tags (OSMnx simplification) and ';'-joined strings resolve
    CONSERVATIVELY to the highest multiplier and are flagged.
    """
    if isinstance(highway, str) and ";" in highway:
        highway = highway.split(";")
    tags = highway if isinstance(highway, (list, tuple)) else [highway]
    tags = [str(t).strip() for t in tags if t not in (None, "")]
    fb = model["fallback"]
    best = None
    flags: list[str] = []
    if len(tags) > 1:
        flags.append("mixed_highway_tags")
    for t in tags:
        entry = model["lookup"].get(t)
        if entry is None:
            entry = ("fallback", float(fb["multiplier"]), float(fb["speed_kph"]))
            flags.append(fb["flag"])
        if best is None or entry[1] > best[1]:
            best = entry
    if best is None:
        best = ("fallback", float(fb["multiplier"]), float(fb["speed_kph"]))
        flags.append(fb["flag"])
    return best[0], best[1], best[2], sorted(set(flags))


def model_summary(model: dict) -> dict:
    """Assumption table exposed by the API (inspectable by judges/users)."""
    raw = model["raw"]
    return {
        "classes": {k: {"multiplier": v["multiplier"], "speed_kph": v["speed_kph"], "highway": v["highway"]}
                    for k, v in raw["classes"].items()},
        "fallback": {"multiplier": raw["fallback"]["multiplier"], "speed_kph": raw["fallback"]["speed_kph"]},
        "note": "Heuristic project assumptions (masterplan section 8); not measured emission factors or live traffic speeds.",
    }
