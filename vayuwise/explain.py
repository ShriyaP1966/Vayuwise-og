"""Explanations of the median model: SHAP (primary) and LIME (optional second view).

Both describe what the *model* did with its inputs, in AQI points. They are not physical
causes, and the difference between SHAP and LIME is not a measure of forecast uncertainty.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property

import numpy as np
import pandas as pd
import shap

from vayuwise.features import CITY_KEYS, DRIVER_GROUPS, FEATURES
from vayuwise.model import ForecastModel, baseline

DRIVER_ORDER = (
    "current_level",
    "typical",
    "wind",
    "humidity_rain",
    "temperature_sun",
    "time_of_day",
    "festival_season",
)
LIME_SAMPLES = 500


@dataclass(frozen=True)
class HourExplanation:
    """prediction = starting_point + average_adjustment + sum(drivers)."""

    target_time: pd.Timestamp
    starting_point: float  # the current reading, or the typical level if there is none
    starting_kind: str  # "reading" | "typical"
    average_adjustment: float  # SHAP expected value of the residual model
    prediction: float
    drivers: dict[str, float]  # driver group -> signed AQI points


def group_contributions(values: np.ndarray) -> dict[str, float]:
    """Sum per-feature contributions into driver groups (all groups present, in order)."""
    sums: dict[str, float] = defaultdict(float)
    for feature, value in zip(FEATURES, values, strict=True):
        sums[DRIVER_GROUPS[feature]] += float(value)
    return {g: round(sums[g], 1) for g in DRIVER_ORDER}


class Explainer:
    """SHAP TreeExplainer on the median model, created once per process."""

    def __init__(self, model: ForecastModel) -> None:
        self.model = model

    @cached_property
    def tree(self) -> shap.TreeExplainer:
        """SHAP TreeExplainer for the median model, built once."""
        return shap.TreeExplainer(self.model.median)

    def shap_hours(self, rows: pd.DataFrame) -> list[HourExplanation]:
        """Grouped SHAP contributions for each forecast hour."""
        x = rows[FEATURES]
        values = np.asarray(self.tree.shap_values(x))
        expected = float(np.ravel(self.tree.expected_value)[0])
        start = baseline(rows)
        kinds = np.where(rows["aqi_at_origin"].isna(), "typical", "reading")
        preds = start + expected + values.sum(axis=1)
        return [
            HourExplanation(
                target_time=rows["target_time"].iloc[i],
                starting_point=round(float(start[i]), 1),
                starting_kind=str(kinds[i]),
                average_adjustment=round(expected, 1),
                prediction=round(float(preds[i]), 1),
                drivers=group_contributions(values[i]),
            )
            for i in range(len(rows))
        ]

    def lime_hour(
        self, row: pd.DataFrame, background: pd.DataFrame, seed: int = 42
    ) -> dict[str, float]:
        """LIME weights for one row, grouped like SHAP. A second view, not an uncertainty."""
        from lime.lime_tabular import LimeTabularExplainer

        def encode(df: pd.DataFrame) -> np.ndarray:
            """Features as a numeric matrix (city as its category code)."""
            out = df[FEATURES].copy()
            out["city"] = out["city"].cat.codes
            return np.asarray(out.to_numpy(dtype=float), dtype=np.float64)

        # Inputs unknown for this row (masked anchors) stay unknown in every perturbation, so
        # LIME cannot credit them.
        unknown = [f for f in FEATURES if f != "city" and pd.isna(row[f].iloc[0])]

        def predict(arr: np.ndarray) -> np.ndarray:
            """Median model prediction for LIME's perturbed rows."""
            df = pd.DataFrame(arr, columns=FEATURES)
            codes = np.clip(np.rint(df["city"]).astype(int), 0, len(CITY_KEYS) - 1)
            df["city"] = pd.Categorical.from_codes(codes, categories=list(CITY_KEYS))
            df[unknown] = np.nan
            return np.asarray(self.model.median.predict(df[FEATURES]), dtype=float)  # residual

        bg = encode(background)
        bg = np.where(np.isnan(bg), np.nanmedian(bg, axis=0), bg)
        point = encode(row)[0]
        point = np.where(np.isnan(point), np.nanmedian(bg, axis=0), point)
        explainer = LimeTabularExplainer(
            bg,
            feature_names=FEATURES,
            categorical_features=[FEATURES.index("city")],
            mode="regression",
            discretize_continuous=False,
            random_state=seed,
        )
        exp = explainer.explain_instance(
            point, predict, num_features=len(FEATURES), num_samples=LIME_SAMPLES
        )
        weights = np.zeros(len(FEATURES))
        for idx, w in exp.as_map()[0]:
            weights[idx] = w * (point[idx] - bg[:, idx].mean()) / (bg[:, idx].std() or 1.0)
        return group_contributions(weights)
