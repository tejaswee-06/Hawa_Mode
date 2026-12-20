"""Chronological splitting + leakage guards."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .dataset import FEATURE_AVAILABILITY_OFFSET_H, FEATURE_COLUMNS


class LeakageError(AssertionError):
    """Raised when a split or feature set could leak future information."""


@dataclass
class ChronologicalSplit:
    train_idx: np.ndarray
    val_idx: np.ndarray
    test_idx: np.ndarray
    val_start: pd.Timestamp
    test_start: pd.Timestamp

    def describe(self, rows: pd.DataFrame) -> dict:
        def span(idx: np.ndarray) -> dict:
            if len(idx) == 0:
                return {"n_rows": 0}
            r = rows.iloc[idx]
            return {
                "n_rows": int(len(idx)),
                "n_origins": int(r["origin_time"].nunique()),
                "origin_start": str(r["origin_time"].min()),
                "origin_end": str(r["origin_time"].max()),
                "target_end": str(r["target_time"].max()),
            }

        return {
            "train": span(self.train_idx),
            "validation": span(self.val_idx),
            "test": span(self.test_idx),
            "purge_rule": "train rows need target_time < validation start; validation rows need target_time < test start",
        }


def chronological_split(rows: pd.DataFrame, train_frac: float = 0.6, val_frac: float = 0.2) -> ChronologicalSplit:
    """Split by ORIGIN time with a per-row purge: a row is only used for training if its *target* time
    precedes the next block, so no label overlaps the evaluation period. No shuffling anywhere."""
    if not 0 < train_frac < 1 or not 0 < val_frac < 1 or train_frac + val_frac >= 1:
        raise ValueError("fractions must satisfy 0 < train, val and train + val < 1")
    origins = np.sort(rows["origin_time"].unique())
    n = len(origins)
    if n < 50:
        raise ValueError(f"need at least 50 distinct origin times for a meaningful split, got {n}")
    val_start = pd.Timestamp(origins[int(n * train_frac)])
    test_start = pd.Timestamp(origins[int(n * (train_frac + val_frac))])
    o, t = rows["origin_time"], rows["target_time"]
    train = np.flatnonzero((t < val_start).to_numpy())
    val = np.flatnonzero(((o >= val_start) & (t < test_start)).to_numpy())
    test = np.flatnonzero((o >= test_start).to_numpy())
    split = ChronologicalSplit(train, val, test, val_start, test_start)
    assert_split_integrity(rows, split)
    return split


def assert_split_integrity(rows: pd.DataFrame, split: ChronologicalSplit) -> None:
    for name, idx in (("train", split.train_idx), ("val", split.val_idx), ("test", split.test_idx)):
        if len(idx) == 0:
            raise LeakageError(f"{name} split is empty")
    tr, va, te = (rows.iloc[i] for i in (split.train_idx, split.val_idx, split.test_idx))
    if not tr["target_time"].max() < va["origin_time"].min():
        raise LeakageError("train targets overlap the validation period")
    if not va["target_time"].max() < te["origin_time"].min():
        raise LeakageError("validation targets overlap the test period")
    if not tr["origin_time"].max() < va["origin_time"].min() < te["origin_time"].min():
        raise LeakageError("splits are not chronologically ordered")
    if set(split.train_idx) & set(split.val_idx) or set(split.val_idx) & set(split.test_idx) or set(split.train_idx) & set(split.test_idx):
        raise LeakageError("row appears in more than one split")


def audit_feature_timing() -> dict[str, int]:
    """Every feature must be observed at or before the forecast origin."""
    missing = [c for c in FEATURE_COLUMNS if c not in FEATURE_AVAILABILITY_OFFSET_H]
    if missing:
        raise LeakageError(f"features without a declared availability time: {missing}")
    future = {c: off for c, off in FEATURE_AVAILABILITY_OFFSET_H.items() if off > 0}
    if future:
        raise LeakageError(f"features use future information: {future}")
    return dict(FEATURE_AVAILABILITY_OFFSET_H)


def assert_same_eval_rows(frames: dict[str, np.ndarray]) -> None:
    """All models (and persistence) must be scored on exactly the same rows."""
    ref = None
    for name, arr in frames.items():
        if ref is None:
            ref = len(arr)
        elif len(arr) != ref:
            raise LeakageError(f"model {name} scored on a different number of rows")
