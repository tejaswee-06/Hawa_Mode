"""Inverse-distance-weighted PM2.5 interpolation with explicit validation."""
from __future__ import annotations

import math
from typing import Iterable, Mapping, Any

EARTH_RADIUS_M = 6_371_008.8


class PollutionDataError(ValueError):
    """Raised when there are no usable pollution samples."""


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between WGS84 coordinates, in metres."""
    values = (lat1, lon1, lat2, lon2)
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("Coordinates must be finite numbers.")
    if not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90):
        raise ValueError("Latitude must be between -90 and 90 degrees.")
    if not (-180 <= lon1 <= 180 and -180 <= lon2 <= 180):
        raise ValueError("Longitude must be between -180 and 180 degrees.")
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def _valid_samples(samples: Iterable[Mapping[str, Any]]) -> list[dict[str, float]]:
    valid: list[dict[str, float]] = []
    for sample in samples:
        try:
            lat = float(sample["latitude"])
            lon = float(sample["longitude"])
            concentration = float(sample.get("pm2_5", sample.get("pm25")))
        except (KeyError, TypeError, ValueError):
            continue
        if not all(math.isfinite(v) for v in (lat, lon, concentration)):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or concentration < 0:
            continue
        valid.append({"latitude": lat, "longitude": lon, "pm2_5": concentration})
    return valid


def estimate_pm25(
    latitude: float,
    longitude: float,
    samples: Iterable[Mapping[str, Any]],
    *,
    power: float = 2.0,
    exact_match_tolerance_m: float = 0.5,
) -> dict[str, float | int]:
    """Estimate background PM2.5 at a point using IDW.

    Returns value, usable sample count, and nearest sample distance. No zero
    concentration fallback is used when data are missing.
    """
    if not math.isfinite(power) or power <= 0:
        raise ValueError("IDW power must be a positive finite number.")
    if not math.isfinite(exact_match_tolerance_m) or exact_match_tolerance_m < 0:
        raise ValueError("exact_match_tolerance_m must be finite and non-negative.")

    valid = _valid_samples(samples)
    if not valid:
        raise PollutionDataError("No valid PM2.5 samples are available for this route.")

    distances = [
        haversine_m(latitude, longitude, sample["latitude"], sample["longitude"])
        for sample in valid
    ]
    nearest_distance = min(distances)
    exact_values = [
        sample["pm2_5"]
        for sample, distance in zip(valid, distances)
        if distance <= exact_match_tolerance_m
    ]
    if exact_values:
        # Multiple requested coordinates can resolve to the same model grid cell.
        # Average colocated values instead of depending on input order.
        return {
            "pm2_5": sum(exact_values) / len(exact_values),
            "sample_count": len(valid),
            "nearest_sample_distance_m": nearest_distance,
        }

    weights = [1.0 / (distance ** power) for distance in distances]
    denominator = sum(weights)
    if denominator <= 0 or not math.isfinite(denominator):
        raise PollutionDataError("IDW weights could not be calculated safely.")
    concentration = sum(
        sample["pm2_5"] * weight for sample, weight in zip(valid, weights)
    ) / denominator
    return {
        "pm2_5": concentration,
        "sample_count": len(valid),
        "nearest_sample_distance_m": nearest_distance,
    }
