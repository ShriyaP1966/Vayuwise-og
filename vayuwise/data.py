"""Load the CPCB AQI history and Open-Meteo weather into one city-hourly table (IST)."""

from __future__ import annotations

import pandas as pd

from vayuwise.aqi import AQI_MAX
from vayuwise.config import CITIES, DATA_PROCESSED, DATA_RAW, WEATHER_VARS

AQI_FILE = DATA_RAW / "cpcb-aqi.csv.gz"
WEATHER_DIR = DATA_RAW / "weather"
CITY_HOURLY = DATA_PROCESSED / "city_hourly.parquet"
HOUR_COLUMNS = [f"{h:02d}:00:00" for h in range(24)]


def city_hourly_aqi(raw: pd.DataFrame) -> pd.DataFrame:
    """Station-day rows (24 hourly columns) -> city-hourly mean AQI across reporting stations.

    Returns columns: city, time, aqi, n_stations, n_clipped. Values above 500 are clipped to the
    top of the CPCB scale; non-positive values are treated as missing.
    """
    names = {c.name: c.key for c in CITIES.values()}
    df = raw[raw["City"].isin(names)].copy()
    df["city"] = df["City"].map(names)
    long = df.melt(
        id_vars=["city", "Station Name", "Date"],
        value_vars=HOUR_COLUMNS,
        var_name="hour",
        value_name="aqi",
    ).dropna(subset=["aqi"])
    long = long[long["aqi"] > 0]
    long["clipped"] = long["aqi"] > AQI_MAX
    long["aqi"] = long["aqi"].clip(upper=AQI_MAX)
    long["time"] = pd.to_datetime(long["Date"]) + pd.to_timedelta(
        long["hour"].str.slice(0, 2).astype(int), unit="h"
    )
    out = (
        long.groupby(["city", "time"])
        .agg(
            aqi=("aqi", "mean"),
            n_stations=("Station Name", "nunique"),
            n_clipped=("clipped", "sum"),
        )
        .reset_index()
    )
    return out


def load_weather(city: str) -> pd.DataFrame:
    """Hourly ERA5 weather for one city (IST, naive timestamps)."""
    df = pd.read_csv(WEATHER_DIR / f"{city}.csv", parse_dates=["time"])
    return df[["time", *WEATHER_VARS]]


def build_city_hourly() -> pd.DataFrame:
    """Hourly grid per city 2018-2023: weather everywhere, AQI where observed (else NaN)."""
    aqi = city_hourly_aqi(pd.read_csv(AQI_FILE))
    frames = []
    for key in CITIES:
        weather = load_weather(key)
        weather.insert(0, "city", key)
        frames.append(weather.merge(aqi[aqi["city"] == key], on=["city", "time"], how="left"))
    table = pd.concat(frames, ignore_index=True)
    table["n_stations"] = table["n_stations"].fillna(0).astype(int)
    table["n_clipped"] = table["n_clipped"].fillna(0).astype(int)
    return table.sort_values(["city", "time"]).reset_index(drop=True)


def load_city_hourly() -> pd.DataFrame:
    """Read the prepared table written by scripts/prepare_data.py."""
    return pd.read_parquet(CITY_HOURLY)
