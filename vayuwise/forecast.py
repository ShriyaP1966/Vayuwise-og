"""Serving-time forecasts: pick the origin, attach the anchor, build rows, predict."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from vayuwise.config import HORIZONS, ORIGIN_HOURS
from vayuwise.features import ANCHORS, Scenario, assemble_rows, derive_weather
from vayuwise.model import ForecastModel

MAX_ANCHOR_LAG_HOURS = 12  # a reading more than this after the origin is not used as an anchor


def latest_origin(now: datetime) -> datetime:
    """Latest forecast origin (06/12/18/20 IST on the hour) at or before `now`."""
    base = now.replace(minute=0, second=0, microsecond=0)
    for back in range(0, 48):
        candidate = base - timedelta(hours=back)
        if candidate.hour in ORIGIN_HOURS:
            return candidate
    raise RuntimeError("no origin found")  # unreachable: origins occur daily


@dataclass(frozen=True)
class Anchor:
    """A current AQI reading used as the model's `aqi_at_origin`."""

    value: float
    observed_at: datetime
    tier: str  # "observed" | "user"
    source: str


def build_serving_rows(
    city: str,
    origin: datetime,
    anchor: Anchor | None,
    weather_raw: pd.DataFrame,
    model: ForecastModel,
) -> tuple[pd.DataFrame, Scenario]:
    """Feature rows for every horizon from `origin`, and the anchor scenario used."""
    usable = (
        anchor is not None
        and timedelta(0) <= anchor.observed_at - origin + timedelta(hours=2)
        and anchor.observed_at - origin <= timedelta(hours=MAX_ANCHOR_LAG_HOURS)
    )
    scenario = Scenario.SINGLE if usable else Scenario.NONE
    anchors = pd.DataFrame(np.nan, index=pd.DatetimeIndex([origin]), columns=ANCHORS)
    if usable and anchor is not None:
        anchors.loc[origin, "aqi_at_origin"] = anchor.value
    weather = derive_weather(weather_raw.asfreq("h"))
    rows = assemble_rows(
        city, pd.DatetimeIndex([origin]), anchors, weather, model.climatology, HORIZONS
    )
    return rows, scenario


def forecast_frame(
    city: str,
    now: datetime,
    anchor: Anchor | None,
    weather_raw: pd.DataFrame,
    model: ForecastModel,
) -> tuple[pd.DataFrame, pd.DataFrame, Scenario, datetime]:
    """Predictions for hours after `now`. Returns (rows, predictions, scenario, origin)."""
    origin = latest_origin(now)
    rows, scenario = build_serving_rows(city, origin, anchor, weather_raw, model)
    future = rows["target_time"] > now.replace(minute=0, second=0, microsecond=0)
    complete = rows[[c for c in rows.columns if c not in ANCHORS]].notna().all(axis=1)
    rows = rows[future & complete].reset_index(drop=True)
    preds = model.predict(rows, scenario)
    return rows, preds, scenario, origin
