"""Shared fixtures for API tests: upstream services mocked, committed models used."""

from collections.abc import Iterator
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vayuwise import api, live
from vayuwise.config import WEATHER_VARS
from vayuwise.live import CityObservation, Station

NOW = datetime(2026, 12, 5, 9, 30)


def fake_weather() -> pd.DataFrame:
    idx = pd.date_range(NOW.replace(hour=0, minute=0) - timedelta(days=1), periods=24 * 4, freq="h")
    rng = np.random.default_rng(1)
    data = {
        "temperature_2m": 20 + 5 * np.sin(np.arange(len(idx)) / 24 * 2 * np.pi),
        "relative_humidity_2m": rng.uniform(40, 80, len(idx)),
        "dew_point_2m": rng.uniform(5, 12, len(idx)),
        "precipitation": np.zeros(len(idx)),
        "surface_pressure": rng.uniform(1005, 1012, len(idx)),
        "cloud_cover": rng.uniform(0, 60, len(idx)),
        "wind_speed_10m": rng.uniform(2, 12, len(idx)),
        "wind_direction_10m": rng.uniform(0, 360, len(idx)),
        "shortwave_radiation": np.clip(600 * np.sin(np.arange(len(idx)) / 24 * 2 * np.pi), 0, None),
    }
    return pd.DataFrame({v: data[v] for v in WEATHER_VARS}, index=idx)


OBS = CityObservation(
    city="delhi",
    aqi=280.0,
    observed_at=NOW.replace(minute=0),
    n_stations=30,
    nearest=Station("Test station, Delhi", 28.6, 77.2, 275.0, "PM2.5", NOW.replace(minute=0), 1.5),
)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    live.CACHE.clear()

    async def weather(city, client):  # type: ignore[no-untyped-def]
        return fake_weather()

    async def observation(city, client):  # type: ignore[no-untyped-def]
        return OBS if city.key == "delhi" else None

    monkeypatch.setattr(api, "weather_forecast", weather)
    monkeypatch.setattr(api, "cpcb_observation", observation)

    async def no_feed(client):  # type: ignore[no-untyped-def]
        return {}

    monkeypatch.setattr(api, "cpcb_feed", no_feed)
    monkeypatch.setattr(api, "now_ist", lambda: NOW)
    with TestClient(api.app) as c:
        yield c
    live.CACHE.clear()
