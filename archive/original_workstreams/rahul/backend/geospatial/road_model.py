"""Road-class model: heuristic PM2.5 multipliers and controlled free-flow speeds."""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "config" / "road_model.json"


def load_road_model(path: Path | str = DEFAULT_PATH) -> dict:
    cfg = json.loads(Path(path).read_text())
    lookup = {}
    for cname, c in cfg["classes"].items():
        for tag in c["highway"]:
            lookup[tag] = (cname, float(c["multiplier"]), float(c["speed_kph"]))
    return {"lookup": lookup, "fallback": cfg["fallback"], "raw": cfg}


def classify_highway(highway, model: dict) -> tuple[str, float, float, list[str]]:
    """Return (class_name, multiplier, speed_kph, flags). List-valued tags resolve CONSERVATIVELY (highest multiplier)."""
    tags = highway if isinstance(highway, (list, tuple)) else [highway]
    tags = [str(t) for t in tags if t not in (None, "")]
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
