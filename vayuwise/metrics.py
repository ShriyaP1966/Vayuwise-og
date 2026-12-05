"""Forecast evaluation metrics."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]


def point_metrics(y: FloatArray, pred: FloatArray) -> dict[str, float]:
    """MAE, RMSE and R2 (rounded for reporting)."""
    err = pred - y
    ss_res = float(np.sum(err**2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return {
        "mae": round(float(np.mean(np.abs(err))), 2),
        "rmse": round(float(np.sqrt(np.mean(err**2))), 2),
        "r2": round(1 - ss_res / ss_tot, 3) if ss_tot > 0 else float("nan"),
    }


def interval_metrics(y: FloatArray, lo: FloatArray, hi: FloatArray) -> dict[str, float]:
    """Empirical coverage and mean width of a prediction interval."""
    return {
        "coverage": round(float(np.mean((y >= lo) & (y <= hi))), 3),
        "mean_width": round(float(np.mean(hi - lo)), 1),
    }


def pinball_loss(y: FloatArray, pred: FloatArray, q: float) -> float:
    """Mean pinball (quantile) loss of predictions at quantile q."""
    diff = y - pred
    return float(np.mean(np.maximum(q * diff, (q - 1) * diff)))
