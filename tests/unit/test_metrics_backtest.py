"""Metric helpers, backtest summaries and HTTP client paths (mocked transport)."""

import asyncio
import json
from datetime import datetime

import httpx
import numpy as np
import pytest

from vayuwise import live
from vayuwise.backtest import bootstrap_ci, insights
from vayuwise.config import CITIES, WEATHER_VARS
from vayuwise.metrics import interval_metrics, pinball_loss, point_metrics


def test_point_metrics() -> None:
    y = np.array([100.0, 200.0, 300.0])
    m = point_metrics(y, y + 10)
    assert m["mae"] == 10 and m["rmse"] == 10
    assert 0.98 < m["r2"] < 1


def test_interval_metrics_and_pinball() -> None:
    y = np.array([1.0, 2.0, 3.0, 4.0])
    m = interval_metrics(y, np.full(4, 1.5), np.full(4, 3.5))
    assert m["coverage"] == 0.5 and m["mean_width"] == 2.0
    assert pinball_loss(y, y, 0.9) == 0
    assert pinball_loss(np.array([10.0]), np.array([0.0]), 0.9) == pytest.approx(9.0)


def test_bootstrap_ci_contains_point_estimate() -> None:
    rng = np.random.default_rng(0)
    ref = rng.uniform(50, 150, 300)
    chosen = ref * 0.8
    lo, hi = bootstrap_ci(chosen, ref, rng)
    assert lo <= 20.0 <= hi


def _group(mae: float, persist: float | None, clim: float, cov: float) -> dict[str, object]:
    return {
        "model": {"mae": mae},
        "persistence": {"mae": persist} if persist is not None else None,
        "climatology": {"mae": clim},
        "interval": {"coverage": cov},
    }


def test_insights_are_generated_from_numbers() -> None:
    cities = {c: _group(20, 25, 30, 0.8) for c in CITIES}
    cities["pune"] = _group(30, 28, 35, 0.75)
    none_cities = {c: _group(30, None, 35, 0.8) for c in CITIES}
    none_cities["lucknow"] = _group(60, None, 65, 0.6)
    metrics = {
        "scenarios": {
            "single": {
                "by_city": cities,
                "by_horizon_band": {
                    "1-6": _group(18, 20, 30, 0.8),
                    "25-36": _group(25, 30, 30, 0.8),
                },
                "by_category": {"good": _group(10, 12, 30, 0.7), "severe": _group(50, 60, 90, 0.6)},
            },
            "none": {"by_city": none_cities, "overall": _group(34, None, 37, 0.8)},
        }
    }
    text = " ".join(insights(metrics))
    assert "Pune" in text and "persistence" in text
    assert "Lucknow" in text and "severe" in text
    assert "MAE 18 at 1-6 h" in text


def _transport(routes: dict[str, httpx.Response]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        for host, resp in routes.items():
            if request.url.host == host:
                return resp
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_weather_forecast_and_cache() -> None:
    live.CACHE.clear()
    times = [f"2026-12-05T{h:02d}:00" for h in range(24)]
    payload = {"hourly": {"time": times, **{v: list(range(24)) for v in WEATHER_VARS}}}
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        assert request.url.host == "api.open-meteo.com"
        assert request.url.params["timezone"] == "Asia/Kolkata"
        return httpx.Response(200, content=json.dumps(payload).encode())

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            df = await live.weather_forecast(CITIES["pune"], client)
            df2 = await live.weather_forecast(CITIES["pune"], client)
            assert len(df) == 24 and df is df2

    asyncio.run(run())
    assert calls["n"] == 1
    live.CACHE.clear()


def test_upstream_errors_are_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    live.CACHE.clear()

    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(live.asyncio, "sleep", no_sleep)

    async def run() -> None:
        transport = _transport({"api.open-meteo.com": httpx.Response(500)})
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(live.UpstreamError):
                await live.weather_forecast(CITIES["delhi"], client)

    asyncio.run(run())
    live.CACHE.clear()


def test_cpcb_observation_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_live import FEED

    live.CACHE.clear()
    monkeypatch.setattr(live, "now_ist", lambda: datetime(2026, 12, 5, 1, 30))

    async def run() -> None:
        transport = _transport({"airquality.cpcb.gov.in": httpx.Response(200, content=FEED)})
        async with httpx.AsyncClient(transport=transport) as client:
            obs = await live.cpcb_observation(CITIES["delhi"], client)
            assert obs is not None and obs.n_stations == 2
            assert await live.cpcb_observation(CITIES["mumbai"], client) is None

    asyncio.run(run())
    live.CACHE.clear()


def test_cpcb_feed_down_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    live.CACHE.clear()

    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(live.asyncio, "sleep", no_sleep)

    async def run() -> None:
        transport = _transport({"airquality.cpcb.gov.in": httpx.Response(503)})
        async with httpx.AsyncClient(transport=transport) as client:
            assert await live.cpcb_observation(CITIES["delhi"], client) is None

    asyncio.run(run())
    live.CACHE.clear()


def test_now_ist_and_client() -> None:
    assert live.now_ist().tzinfo is None
    client = live.new_client()
    assert client.follow_redirects is False
    asyncio.run(client.aclose())


def test_probe_upstreams_reports_status() -> None:
    async def run() -> dict[str, str]:
        transport = _transport(
            {
                "api.open-meteo.com": httpx.Response(429),
                "airquality.cpcb.gov.in": httpx.Response(200, content=b"<AqIndex/>"),
            }
        )
        async with httpx.AsyncClient(transport=transport) as client:
            return await live.probe_upstreams(client)

    assert asyncio.run(run()) == {"open_meteo": "HTTP 429", "cpcb_feed": "ok"}


def test_cpcb_failure_is_cached() -> None:
    live.CACHE.clear()
    live._LAST_GOOD_FEED.clear()
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("timed out", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for key in ("delhi", "mumbai", "pune"):
                assert await live.cpcb_observation(CITIES[key], client) is None

    asyncio.run(run())
    assert calls["n"] == 2  # one retry with backoff, then the failure is cached
    live.CACHE.clear()


@pytest.mark.parametrize(("hour", "expect_reading"), [(3, True), (5, False)])
def test_cpcb_outage_falls_back_to_last_fresh_feed(
    monkeypatch: pytest.MonkeyPatch, hour: int, expect_reading: bool
) -> None:
    """After an outage, the last good fetch is used only while its readings are within 3 h."""
    from tests.unit.test_live import FEED

    live.CACHE.clear()
    live._LAST_GOOD_FEED.clear()
    state = {"up": True}

    def handler(request: httpx.Request) -> httpx.Response:
        if state["up"]:
            return httpx.Response(200, content=FEED)
        raise httpx.ConnectTimeout("timed out", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            monkeypatch.setattr(live, "now_ist", lambda: datetime(2026, 12, 5, 1, 30))
            assert await live.cpcb_observation(CITIES["delhi"], client) is not None
            state["up"] = False
            live.CACHE.clear()  # the cached fetch expires; the next fetch fails
            monkeypatch.setattr(live, "now_ist", lambda: datetime(2026, 12, 5, hour, 30))
            obs = await live.cpcb_observation(CITIES["delhi"], client)
            assert (obs is not None) is expect_reading
            if obs is not None:  # labelled with its real observation time, never "now"
                assert obs.observed_at == datetime(2026, 12, 5, 1, 0)

    asyncio.run(run())
    live.CACHE.clear()
    live._LAST_GOOD_FEED.clear()
