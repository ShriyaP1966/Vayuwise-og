"""Conformalised quantile regression (CQR), calibrated per anchor scenario and horizon band.

Romano, Patterson & Candes (2019): with raw quantile predictions (lo, hi) and calibration
targets y, the conformity score is max(lo - y, y - hi). Widening both ends by the
ceil((n + 1)(1 - alpha)) / n empirical quantile of the scores gives finite-sample marginal
coverage of at least 1 - alpha on exchangeable data.
"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt

HORIZON_BANDS: tuple[tuple[int, int], ...] = ((1, 6), (7, 12), (13, 24), (25, 36))

FloatArray = npt.NDArray[np.float64]


def band_label(lo: int, hi: int) -> str:
    """Label for a horizon band, such as '7-12'."""
    return f"{lo}-{hi}"


def band_of(horizon: int) -> str:
    """Horizon band label ('1-6', '7-12', '13-24', '25-36') for an hour ahead."""
    for lo, hi in HORIZON_BANDS:
        if lo <= horizon <= hi:
            return band_label(lo, hi)
    raise ValueError(f"horizon out of range: {horizon}")


def bands_of(horizons: npt.ArrayLike) -> npt.NDArray[np.str_]:
    """Horizon band label for each hour ahead in an array."""
    h = np.asarray(horizons)
    out = np.empty(h.shape, dtype=object)
    for lo, hi in HORIZON_BANDS:
        out[(h >= lo) & (h <= hi)] = band_label(lo, hi)
    return out.astype(str)


def conformal_offset(lo: FloatArray, hi: FloatArray, y: FloatArray, coverage: float) -> float:
    """CQR widening for nominal `coverage` (e.g. 0.8)."""
    scores = np.maximum(lo - y, y - hi)
    n = len(scores)
    if n == 0:
        raise ValueError("no calibration rows")
    level = min(1.0, math.ceil((n + 1) * coverage) / n)
    return float(np.quantile(scores, level, method="higher"))


def calibration_key(scenario: str, band: str) -> str:
    """Key for one scenario x horizon band conformal offset."""
    return f"{scenario}|{band}"


def sorted_quantiles(
    q10: FloatArray, q50: FloatArray, q90: FloatArray
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Fix quantile crossing by sorting the three predictions row-wise."""
    stacked = np.sort(np.vstack([q10, q50, q90]), axis=0)
    return stacked[0], stacked[1], stacked[2]


def apply_interval(
    q10: FloatArray,
    q90: FloatArray,
    offset: float | FloatArray,
    floor: float = 0.0,
    cap: float = 500.0,
) -> tuple[FloatArray, FloatArray]:
    """Calibrated interval [q10 - offset, q90 + offset], clipped to the AQI scale."""
    return np.clip(q10 - offset, floor, cap), np.clip(q90 + offset, floor, cap)
