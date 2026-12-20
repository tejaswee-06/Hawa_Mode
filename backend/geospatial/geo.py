"""Great-circle helpers (single implementation for the whole backend).

Merged from Tejaswee's `exposure/idw.py::haversine_m` (input validation) and
Rahul's vectorised NumPy snapping in `graph_validation.py`.
"""
from __future__ import annotations

import math

import numpy as np

EARTH_RADIUS_M = 6_371_008.8


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 points, in metres."""
    for value in (lat1, lon1, lat2, lon2):
        if not math.isfinite(float(value)):
            raise ValueError("Coordinates must be finite numbers.")
    if not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90):
        raise ValueError("Latitude must be between -90 and 90 degrees.")
    if not (-180 <= lon1 <= 180 and -180 <= lon2 <= 180):
        raise ValueError("Longitude must be between -180 and 180 degrees.")
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = p2 - p1
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def haversine_vec(lats: np.ndarray, lons: np.ndarray, lat: float, lon: float) -> np.ndarray:
    """Vectorised great-circle distance from many points to one point, in metres."""
    ys = np.radians(np.asarray(lats, dtype=float))
    xs = np.radians(np.asarray(lons, dtype=float))
    p1, l1 = math.radians(lat), math.radians(lon)
    a = np.sin((ys - p1) / 2) ** 2 + math.cos(p1) * np.cos(ys) * np.sin((xs - l1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.minimum(1.0, a)))


def haversine_pairs(lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray) -> np.ndarray:
    """Element-wise great-circle distance between two arrays of points, in metres."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dlat = p2 - p1
    dlon = np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dlat / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.minimum(1.0, a)))


def polyline_midpoint(coords: list[list[float]]) -> tuple[float, float]:
    """Along-polyline midpoint of [[lon, lat], ...]; returns (lat, lon). From Tejaswee's route_service."""
    if len(coords) < 2:
        lon, lat = coords[0]
        return float(lat), float(lon)
    seg = [haversine_m(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0]) for i in range(len(coords) - 1)]
    half = sum(seg) / 2.0
    run = 0.0
    for i, s in enumerate(seg):
        if run + s >= half and s > 0:
            f = (half - run) / s
            lon1, lat1 = coords[i]
            lon2, lat2 = coords[i + 1]
            return lat1 + f * (lat2 - lat1), lon1 + f * (lon2 - lon1)
        run += s
    return float(coords[-1][1]), float(coords[-1][0])
