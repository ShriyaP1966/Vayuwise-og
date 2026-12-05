"""Upstream clients: Open-Meteo forecast weather and the CPCB station feed.

Only fixed upstream hosts are contacted (no user-supplied URLs). Calls have timeouts, a retry
and an in-process TTL cache, so each upstream is hit at most once per city per TTL.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
import xml.etree.ElementTree as ET  # noqa: S405 - parses a fixed government feed, see _parse_feed
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, TypeVar
from zoneinfo import ZoneInfo

import httpx
import pandas as pd

from vayuwise.config import CITIES, WEATHER_VARS, City

log = logging.getLogger("vayuwise.live")
IST = ZoneInfo("Asia/Kolkata")
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CPCB_FEED_URL = "https://airquality.cpcb.gov.in/caaqms/rss_feed"
WEATHER_TTL = 30 * 60
CPCB_TTL = 15 * 60
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
STATION_FRESHNESS = timedelta(hours=3)  # station readings older than this are ignored
USER_AGENT = "Vayuwise/1.0 (+https://github.com/ShriyaP1966/Vayuwise)"

T = TypeVar("T")


class UpstreamError(RuntimeError):
    """An upstream data source failed; the message is safe to show to users."""


def now_ist() -> datetime:
    """Current time in IST as a naive datetime (all model timestamps are naive IST)."""
    return datetime.now(IST).replace(tzinfo=None)


@dataclass
class _Entry:
    value: Any
    expires: float


@dataclass
class TTLCache:
    """A tiny async-safe TTL cache with per-key locks (one upstream call per key at a time)."""

    entries: dict[str, _Entry] = field(default_factory=dict)
    locks: dict[str, asyncio.Lock] = field(default_factory=dict)

    async def get(self, key: str, ttl: float, loader: Callable[[], Awaitable[T]]) -> T:
        """Cached value for key, loading it at most once at a time when expired."""
        entry = self.entries.get(key)
        if entry and entry.expires > time.monotonic():
            return entry.value  # type: ignore[no-any-return]
        lock = self.locks.setdefault(key, asyncio.Lock())
        async with lock:
            entry = self.entries.get(key)
            if entry and entry.expires > time.monotonic():
                return entry.value  # type: ignore[no-any-return]
            value = await loader()
            self.entries[key] = _Entry(value, time.monotonic() + ttl)
            return value

    def clear(self) -> None:
        """Drop every cached value."""
        self.entries.clear()


CACHE = TTLCache()


async def _get(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, Any] | None = None,
    attempts: int = 2,
) -> bytes:
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            resp = await client.get(url, params=params, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            return resp.content
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            last = exc
            log.warning("upstream %s failed: %s", httpx.URL(url).host, _describe(exc))
            await asyncio.sleep(0.5 * (attempt + 1))
    raise UpstreamError(f"upstream unavailable: {type(last).__name__}")


def _describe(exc: Exception) -> str:
    """Short, secret-free description of an upstream failure."""
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    return type(exc).__name__


async def probe_upstreams(client: httpx.AsyncClient) -> dict[str, str]:
    """One uncached request to each fixed upstream; 'ok' or a short failure description."""
    city = CITIES["delhi"]
    checks: dict[str, tuple[str, dict[str, Any] | None]] = {
        "open_meteo": (
            OPEN_METEO_URL,
            {
                "latitude": city.lat,
                "longitude": city.lon,
                "hourly": "temperature_2m",
                "forecast_days": 1,
                "timezone": "Asia/Kolkata",
            },
        ),
        "cpcb_feed": (CPCB_FEED_URL, None),
    }
    out = {}
    for name, (url, params) in checks.items():
        try:
            resp = await client.get(url, params=params, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            out[name] = "ok"
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            out[name] = _describe(exc)
    return out


# --- Weather -------------------------------------------------------------------------------


def parse_weather(payload: dict[str, Any]) -> pd.DataFrame:
    """Open-Meteo hourly JSON -> DataFrame indexed by naive IST hour with WEATHER_VARS."""
    hourly = payload["hourly"]
    frame = pd.DataFrame({v: hourly[v] for v in WEATHER_VARS})
    frame.index = pd.DatetimeIndex(pd.to_datetime(hourly["time"]), name="time")
    return frame.astype(float)


async def weather_forecast(city: City, client: httpx.AsyncClient) -> pd.DataFrame:
    """Hourly weather from yesterday to +3 days (the past day feeds 3-6 h lag features)."""

    async def load() -> pd.DataFrame:
        """Fetch from the upstream (called only on a cache miss)."""
        import json

        params = {
            "latitude": city.lat,
            "longitude": city.lon,
            "hourly": ",".join(WEATHER_VARS),
            "timezone": "Asia/Kolkata",
            "past_days": 1,
            "forecast_days": 3,
        }
        return parse_weather(json.loads(await _get(client, OPEN_METEO_URL, params)))

    return await CACHE.get(f"weather:{city.key}", WEATHER_TTL, load)


# --- CPCB station feed (Tier 1) ------------------------------------------------------------


@dataclass(frozen=True)
class Station:
    """One CPCB station reading from the live feed."""

    name: str
    lat: float
    lon: float
    aqi: float
    dominant: str
    observed_at: datetime
    distance_km: float


@dataclass(frozen=True)
class CityObservation:
    """Mean official AQI across a city's fresh CPCB stations (as in the training data)."""

    city: str
    aqi: float
    observed_at: datetime
    n_stations: int
    nearest: Station


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km between two points."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _parse_feed(content: bytes) -> dict[str, list[Station]]:
    """Parse the CPCB XML feed into stations per supported city.

    The feed is fetched only from the fixed CPCB host; the stdlib parser does not resolve
    external entities, and a DOCTYPE is rejected outright as a precaution.
    """
    if b"<!DOCTYPE" in content[:2048].upper():
        raise UpstreamError("unexpected feed format")
    root = ET.fromstring(content)  # noqa: S314
    names = {c.name: c for c in CITIES.values()}
    out: dict[str, list[Station]] = {}
    for city_el in root.iter("City"):
        city = names.get(city_el.get("id", ""))
        if city is None:
            continue
        stations = []
        for st in city_el.iter("Station"):
            aqi_el = st.find("Air_Quality_Index")
            try:
                value = float(aqi_el.get("Value", "")) if aqi_el is not None else math.nan
                lat, lon = float(st.get("latitude", "")), float(st.get("longitude", ""))
                when = datetime.strptime(st.get("lastupdate", ""), "%d-%m-%Y %H:%M:%S")
            except ValueError:
                continue
            if not 0 < value <= 500 or aqi_el is None:
                continue
            stations.append(
                Station(
                    name=st.get("id", "unknown station"),
                    lat=lat,
                    lon=lon,
                    aqi=value,
                    dominant=aqi_el.get("Predominant_Parameter", ""),
                    observed_at=when,
                    distance_km=round(haversine_km(city.lat, city.lon, lat, lon), 1),
                )
            )
        out.setdefault(city.key, []).extend(stations)
    return out


def summarise_city(city: str, stations: list[Station], now: datetime) -> CityObservation | None:
    """City mean over stations reporting within STATION_FRESHNESS of now, else None."""
    fresh = [s for s in stations if timedelta(0) <= now - s.observed_at <= STATION_FRESHNESS]
    if not fresh:
        return None
    latest = max(s.observed_at for s in fresh)
    current = [s for s in fresh if s.observed_at == latest]
    return CityObservation(
        city=city,
        aqi=round(sum(s.aqi for s in current) / len(current), 1),
        observed_at=latest,
        n_stations=len(current),
        nearest=min(current, key=lambda s: s.distance_km),
    )


async def cpcb_observation(city: City, client: httpx.AsyncClient) -> CityObservation | None:
    """Latest CPCB city observation, or None if the feed is down or has no fresh readings."""

    feed = await cpcb_feed(client)
    return summarise_city(city.key, feed.get(city.key, []), now_ist())


_LAST_GOOD_FEED: dict[str, list[Station]] = {}


async def cpcb_feed(client: httpx.AsyncClient) -> dict[str, list[Station]]:
    """Stations per city from the CPCB feed, retried once with backoff.

    If the feed cannot be reached, the last successful fetch is returned instead (or {} if
    there is none). Callers still apply STATION_FRESHNESS to every station, so an old fetch
    can never be shown as current. Results, including fallbacks, are cached for CPCB_TTL.
    """

    async def load() -> dict[str, list[Station]]:
        """Fetch from the upstream (called only on a cache miss)."""
        try:
            feed = _parse_feed(await _get(client, CPCB_FEED_URL, attempts=2))
        except (UpstreamError, ET.ParseError):
            return dict(_LAST_GOOD_FEED)
        _LAST_GOOD_FEED.clear()
        _LAST_GOOD_FEED.update(feed)
        return feed

    return await CACHE.get("cpcb:feed", CPCB_TTL, load)


def new_client() -> httpx.AsyncClient:
    """HTTP client for the fixed upstreams: bounded timeouts, no redirects."""
    return httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False)
