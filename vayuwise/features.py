"""Feature construction shared by training, backtesting and serving.

Every row is (city, forecast origin t0, horizon h) -> target AQI at t0 + h. Inputs are limited
to what is knowable at t0:

* AQI anchors use observations at or before t0 only (and can be masked as a group).
* Weather at the target hour comes from reanalysis in training and from the Open-Meteo
  forecast when serving (the "perfect prognosis" gap is documented in MODEL_CARD.md).
* Calendar and climatology (from training years only) are known in advance.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

import numpy as np
import pandas as pd

from vayuwise.config import CITIES, ORIGIN_HOURS

ANCHOR_FRESHNESS_HOURS = 2  # an observation older than this at t0 counts as missing

# Lakshmi Puja dates. 2018 and 2021-2026 cross-checked against Drik Panchang and/or
# timeanddate.com; 2019 and 2020 match the Kartika new moon but could not be confirmed from a
# primary page during development.
DIWALI_DATES: tuple[date, ...] = (
    date(2018, 11, 7),
    date(2019, 10, 27),
    date(2020, 11, 14),
    date(2021, 11, 4),
    date(2022, 10, 24),
    date(2023, 11, 12),
    date(2024, 10, 31),
    date(2025, 10, 20),
    date(2026, 11, 8),
)
DIWALI_WINDOW = (-1, 3)  # days before / after Lakshmi Puja flagged as the festival window
CROP_BURNING_CITIES = frozenset({"delhi", "lucknow"})  # north India, Oct-Nov residue burning
CROP_BURNING_MONTHS = frozenset({10, 11})

CITY_KEYS: tuple[str, ...] = tuple(CITIES)


class Scenario(StrEnum):
    """How much recent AQI is known at the origin."""

    FULL = "full"  # an hourly series: level, 6 h and 24 h means, 24 h change
    SINGLE = "single"  # one current reading (e.g. user-entered)
    NONE = "none"  # no reading; weather, calendar and climatology only


ANCHORS = ["aqi_at_origin", "aqi_mean_6h", "aqi_mean_24h", "aqi_change_24h"]
SCENARIO_ANCHORS: dict[Scenario, list[str]] = {
    Scenario.FULL: ANCHORS,
    Scenario.SINGLE: ["aqi_at_origin"],
    Scenario.NONE: [],
}

WEATHER_FEATURES = [
    "wind_speed",
    "wind_dir_sin",
    "wind_dir_cos",
    "wind_mean_since_origin",
    "humidity",
    "temperature",
    "dewpoint_depression",
    "pressure_tendency_3h",
    "rain_6h",
    "shortwave",
    "cloud_cover",
]
CALENDAR_FEATURES = ["hour", "dow", "month", "diwali", "crop_burning"]
FEATURES = [
    "city",
    "origin_hour",
    "horizon",
    *CALENDAR_FEATURES,
    *ANCHORS,
    "climatology",
    *WEATHER_FEATURES,
]

# Feature -> driver group shown in the Why panel.
DRIVER_GROUPS: dict[str, str] = {
    **{f: "current_level" for f in ANCHORS},
    "climatology": "typical",
    "month": "typical",
    "city": "typical",
    **{f: "wind" for f in ("wind_speed", "wind_dir_sin", "wind_dir_cos", "wind_mean_since_origin")},
    **{
        f: "humidity_rain"
        for f in ("humidity", "dewpoint_depression", "rain_6h", "pressure_tendency_3h")
    },
    **{f: "temperature_sun" for f in ("temperature", "shortwave", "cloud_cover")},
    **{f: "time_of_day" for f in ("hour", "dow", "origin_hour", "horizon")},
    "diwali": "festival_season",
    "crop_burning": "festival_season",
}


def derive_weather(raw: pd.DataFrame) -> pd.DataFrame:
    """Raw Open-Meteo hourly columns (continuous hourly DatetimeIndex) -> model weather inputs."""
    rad = np.deg2rad(raw["wind_direction_10m"])
    out = pd.DataFrame(index=raw.index)
    out["wind_speed"] = raw["wind_speed_10m"]
    out["wind_dir_sin"] = np.sin(rad)
    out["wind_dir_cos"] = np.cos(rad)
    out["humidity"] = raw["relative_humidity_2m"]
    out["temperature"] = raw["temperature_2m"]
    out["dewpoint_depression"] = raw["temperature_2m"] - raw["dew_point_2m"]
    out["pressure_tendency_3h"] = raw["surface_pressure"] - raw["surface_pressure"].shift(3)
    out["rain_6h"] = raw["precipitation"].rolling(6, min_periods=1).sum()
    out["shortwave"] = raw["shortwave_radiation"]
    out["cloud_cover"] = raw["cloud_cover"]
    out["wind_cum"] = raw["wind_speed_10m"].fillna(0).cumsum()
    return out


def anchor_series(aqi: pd.Series) -> pd.DataFrame:
    """Anchor features for every hour of a continuous hourly AQI series (past data only)."""
    level = aqi.ffill(limit=ANCHOR_FRESHNESS_HOURS)
    return pd.DataFrame(
        {
            "aqi_at_origin": level,
            "aqi_mean_6h": aqi.rolling(6, min_periods=4).mean(),
            "aqi_mean_24h": aqi.rolling(24, min_periods=16).mean(),
            "aqi_change_24h": level - level.shift(24),
        },
        index=aqi.index,
    )


def calendar_features(city: str, times: pd.DatetimeIndex) -> pd.DataFrame:
    """Calendar columns for target timestamps (IST)."""
    days = times.normalize()
    diwali = np.zeros(len(times), dtype=bool)
    lo, hi = DIWALI_WINDOW
    for d in DIWALI_DATES:
        ts = pd.Timestamp(d)
        diwali |= (days >= ts + pd.Timedelta(days=lo)) & (days <= ts + pd.Timedelta(days=hi))
    crop = np.isin(times.month, list(CROP_BURNING_MONTHS)) & (city in CROP_BURNING_CITIES)
    return pd.DataFrame(
        {
            "hour": times.hour,
            "dow": times.day_of_week,
            "month": times.month,
            "diwali": diwali.astype(int),
            "crop_burning": crop.astype(int),
        }
    )


def climatology_table(table: pd.DataFrame) -> pd.DataFrame:
    """Mean observed AQI by city, month and hour (pass training years only)."""
    t = table.dropna(subset=["aqi"])
    return (
        t.groupby(
            [t["city"], t["time"].dt.month.rename("month"), t["time"].dt.hour.rename("hour")]
        )["aqi"]
        .mean()
        .rename("climatology")
        .reset_index()
    )


def assemble_rows(
    city: str,
    origins: pd.DatetimeIndex,
    anchors: pd.DataFrame,
    weather: pd.DataFrame,
    climatology: pd.DataFrame,
    horizons: tuple[int, ...],
) -> pd.DataFrame:
    """Build one row per (origin, horizon).

    `anchors` is indexed like `origins` with the ANCHORS columns (NaN = unknown); `weather` is
    the output of `derive_weather`, indexed by hour, covering every target time.
    """
    n_o, n_h = len(origins), len(horizons)
    origin_rep = origins.repeat(n_h)
    hz = np.tile(np.asarray(horizons), n_o)
    target = origin_rep + pd.to_timedelta(hz, unit="h")

    rows = pd.DataFrame(
        {"origin": origin_rep, "target_time": target, "origin_hour": origin_rep.hour, "horizon": hz}
    )
    rows = pd.concat([rows, calendar_features(city, pd.DatetimeIndex(target))], axis=1)
    anc = anchors.reindex(origins)[ANCHORS].to_numpy().repeat(n_h, axis=0)
    rows[ANCHORS] = anc

    w = weather.reindex(target)
    for col in WEATHER_FEATURES:
        if col != "wind_mean_since_origin":
            rows[col] = w[col].to_numpy()
    cum_origin = weather["wind_cum"].reindex(origin_rep).to_numpy()
    rows["wind_mean_since_origin"] = (w["wind_cum"].to_numpy() - cum_origin) / hz

    clim = climatology[climatology["city"] == city].set_index(["month", "hour"])["climatology"]
    keys = pd.MultiIndex.from_arrays([rows["month"], rows["hour"]])
    rows["climatology"] = clim.reindex(keys).to_numpy()
    rows["city"] = pd.Categorical([city] * len(rows), categories=list(CITY_KEYS))
    return rows


def apply_scenario(rows: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    """Hide the anchors that are unknown under `scenario`."""
    out = rows.copy()
    keep = SCENARIO_ANCHORS[scenario]
    out[[a for a in ANCHORS if a not in keep]] = np.nan
    return out


def build_history_rows(
    table: pd.DataFrame, climatology: pd.DataFrame, horizons: tuple[int, ...]
) -> pd.DataFrame:
    """All (city, origin, horizon) rows from the prepared city-hourly table, with targets."""
    frames = []
    for city, grp in table.groupby("city", observed=True):
        g = grp.set_index("time").sort_index()
        g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="h"))
        anchors = anchor_series(g["aqi"])
        weather = derive_weather(g)
        origins = g.index[np.isin(g.index.hour, ORIGIN_HOURS)]
        rows = assemble_rows(str(city), origins, anchors, weather, climatology, horizons)
        rows["target"] = g["aqi"].reindex(rows["target_time"]).to_numpy()
        frames.append(rows)
    out = pd.concat(frames, ignore_index=True)
    out["city"] = pd.Categorical(out["city"], categories=list(CITY_KEYS))
    return out
