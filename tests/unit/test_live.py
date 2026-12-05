"""Upstream client tests (no network)."""

import asyncio
from datetime import datetime, timedelta

import pytest

from vayuwise.config import CITIES, WEATHER_VARS
from vayuwise.forecast import latest_origin
from vayuwise.live import (
    TTLCache,
    UpstreamError,
    _parse_feed,
    haversine_km,
    parse_weather,
    summarise_city,
)

FEED = b"""<?xml version='1.0' encoding='UTF-8'?>
<AqIndex><Country id="India">
 <State id="Delhi"><City id="Delhi">
  <Station id="Near, Delhi" lastupdate="05-12-2026 01:00:00" latitude="28.62" longitude="77.21">
   <Pollutant_Index id="PM2.5" Min="1" Max="2" Avg="2" Hourly_sub_index="3"/>
   <Air_Quality_Index Value="300" Predominant_Parameter="PM2.5"/>
  </Station>
  <Station id="Far, Delhi" lastupdate="05-12-2026 01:00:00" latitude="28.80" longitude="77.00">
   <Air_Quality_Index Value="200" Predominant_Parameter="PM10"/>
  </Station>
  <Station id="Old, Delhi" lastupdate="04-12-2026 10:00:00" latitude="28.6" longitude="77.2">
   <Air_Quality_Index Value="450" Predominant_Parameter="PM10"/>
  </Station>
  <Station id="No AQI, Delhi" lastupdate="05-12-2026 01:00:00" latitude="28.6" longitude="77.2"/>
 </City></State>
 <State id="Goa"><City id="Panaji"><Station id="X" lastupdate="05-12-2026 01:00:00"
   latitude="15" longitude="73"><Air_Quality_Index Value="40" Predominant_Parameter="PM10"/>
 </Station></City></State>
</Country></AqIndex>"""


def test_parse_feed_keeps_supported_cities_and_valid_stations() -> None:
    feed = _parse_feed(FEED)
    assert set(feed) == {"delhi"}
    assert {s.name for s in feed["delhi"]} == {"Near, Delhi", "Far, Delhi", "Old, Delhi"}


def test_parse_feed_rejects_doctype() -> None:
    with pytest.raises(UpstreamError):
        _parse_feed(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><AqIndex/>')


def test_summarise_uses_fresh_latest_stations() -> None:
    stations = _parse_feed(FEED)["delhi"]
    obs = summarise_city("delhi", stations, datetime(2026, 12, 5, 2, 10))
    assert obs is not None
    assert obs.aqi == 250.0 and obs.n_stations == 2
    assert obs.nearest.name == "Near, Delhi"
    assert obs.nearest.distance_km < 2


def test_summarise_stale_returns_none() -> None:
    stations = _parse_feed(FEED)["delhi"]
    assert summarise_city("delhi", stations, datetime(2026, 12, 5, 9, 0)) is None


def test_haversine() -> None:
    d = CITIES["delhi"]
    m = CITIES["mumbai"]
    assert 1100 < haversine_km(d.lat, d.lon, m.lat, m.lon) < 1200


def test_parse_weather() -> None:
    times = [f"2026-12-05T{h:02d}:00" for h in range(3)]
    payload = {"hourly": {"time": times, **{v: [1, 2, 3] for v in WEATHER_VARS}}}
    df = parse_weather(payload)
    assert list(df.columns) == list(WEATHER_VARS)
    assert df.index[0] == datetime(2026, 12, 5, 0)


def test_ttl_cache_calls_loader_once() -> None:
    cache = TTLCache()
    calls = 0

    async def loader() -> int:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        return 7

    async def run() -> list[int]:
        return await asyncio.gather(*(cache.get("k", 60, loader) for _ in range(5)))

    assert asyncio.run(run()) == [7] * 5
    assert calls == 1
    cache.clear()
    assert cache.entries == {}


@pytest.mark.parametrize(
    ("now", "origin"),
    [
        (datetime(2026, 12, 5, 2, 30), datetime(2026, 12, 4, 20)),
        (datetime(2026, 12, 5, 6, 0), datetime(2026, 12, 5, 6)),
        (datetime(2026, 12, 5, 13, 59), datetime(2026, 12, 5, 12)),
        (datetime(2026, 12, 5, 19, 10), datetime(2026, 12, 5, 18)),
        (datetime(2026, 12, 5, 23, 0), datetime(2026, 12, 5, 20)),
    ],
)
def test_latest_origin(now: datetime, origin: datetime) -> None:
    assert latest_origin(now) == origin
    assert now - latest_origin(now) < timedelta(hours=11)
