"""Load the trained forecast bundle and produce calibrated quantile forecasts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from vayuwise.calibrate import apply_interval, bands_of, calibration_key, sorted_quantiles
from vayuwise.config import MODEL_DIR, QUANTILES
from vayuwise.features import FEATURES, Scenario


def quantile_file(q: float) -> str:
    """File name of the booster for quantile q."""
    return f"lgbm_q{round(q * 100):02d}.txt"


def baseline(rows: pd.DataFrame) -> np.ndarray:
    """Starting point the models adjust: the current reading if known, else climatology.

    The boosters predict target - baseline, so persistence is the default and weather,
    calendar and recent-trend inputs correct it.
    """
    anchor = rows["aqi_at_origin"].to_numpy(dtype=float)
    clim = rows["climatology"].to_numpy(dtype=float)
    return np.asarray(np.where(np.isnan(anchor), clim, anchor), dtype=np.float64)


@dataclass
class ForecastModel:
    """Quantile LightGBM models + CQR offsets + training-years climatology."""

    boosters: dict[float, lgb.Booster]
    climatology: pd.DataFrame
    offsets: dict[str, float]
    meta: dict[str, Any]

    @classmethod
    def load(cls, model_dir: Path = MODEL_DIR) -> ForecastModel:
        """Load the boosters, conformal offsets and climatology from disk."""
        boosters = {q: lgb.Booster(model_file=str(model_dir / quantile_file(q))) for q in QUANTILES}
        climatology = pd.read_csv(model_dir / "climatology.csv")
        offsets = json.loads((model_dir / "calibration.json").read_text())["offsets"]
        meta = json.loads((model_dir / "meta.json").read_text())
        return cls(boosters, climatology, offsets, meta)

    @property
    def median(self) -> lgb.Booster:
        """The median (q50) booster, used for point forecasts and SHAP."""
        return self.boosters[0.5]

    def raw_quantiles(self, rows: pd.DataFrame) -> dict[float, np.ndarray]:
        """Uncalibrated quantiles in AQI: baseline + the boosters' predicted residuals."""
        x = rows[FEATURES]
        base = baseline(rows)
        return {q: base + np.asarray(b.predict(x), dtype=float) for q, b in self.boosters.items()}

    def predict(self, rows: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
        """p10 / p50 / p90 per row, with the interval calibrated for `scenario` and horizon band."""
        raw = self.raw_quantiles(rows)
        q10, q50, q90 = sorted_quantiles(raw[0.1], raw[0.5], raw[0.9])
        offsets = np.array(
            [self.offsets[calibration_key(scenario.value, b)] for b in bands_of(rows["horizon"])]
        )
        lo, hi = apply_interval(q10, q90, offsets)
        return pd.DataFrame({"p10": lo, "p50": np.clip(q50, 0, 500), "p90": hi}, index=rows.index)
