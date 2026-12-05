"""Central configuration: cities, weather variables, time splits, model settings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
MODEL_DIR = ROOT / "models"


@dataclass(frozen=True)
class City:
    """A supported city: key, display name and coordinates."""

    key: str
    name: str
    lat: float
    lon: float


CITIES: dict[str, City] = {
    c.key: c
    for c in (
        City("delhi", "Delhi", 28.6139, 77.2090),
        City("mumbai", "Mumbai", 19.0760, 72.8777),
        City("pune", "Pune", 18.5204, 73.8567),
        City("bengaluru", "Bengaluru", 12.9716, 77.5946),
        City("hyderabad", "Hyderabad", 17.3850, 78.4867),
        City("chennai", "Chennai", 13.0827, 80.2707),
        City("kolkata", "Kolkata", 22.5726, 88.3639),
        City("lucknow", "Lucknow", 26.8467, 80.9462),
        City("ahmedabad", "Ahmedabad", 23.0225, 72.5714),
    )
}

# Hourly weather variables. Names are identical in the Open-Meteo archive
# (training, ERA5 reanalysis) and forecast (serving) APIs.
WEATHER_VARS: tuple[str, ...] = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation",
    "surface_pressure",
    "cloud_cover",
    "wind_speed_10m",
    "wind_direction_10m",
    "shortwave_radiation",
)

# Chronological split (no leakage): train -> calibrate intervals -> final test.
TRAIN_END = "2021-12-31 23:00"
CALIB_END = "2022-12-31 23:00"
TRAIN_START = "2018-01-01 00:00"

# Forecast origins (IST hours) and horizons (hours ahead of the origin).
ORIGIN_HOURS = (6, 12, 18, 20)
HORIZONS = tuple(range(1, 37))
QUANTILES = (0.1, 0.5, 0.9)
NOMINAL_COVERAGE = 0.8

ANCHOR_MASK_RATE = 0.35  # share of training rows where recent-AQI inputs are hidden
RANDOM_STATE = 42
