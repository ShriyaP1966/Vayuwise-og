"""API contract tests with upstream services mocked (uses the committed models)."""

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


def test_health_and_cities(client: TestClient) -> None:
    assert client.get("/api/v1/health").json()["status"] == "ok"
    cities = client.get("/api/v1/cities").json()
    assert len(cities) == 9
    info = client.get("/api/v1/model").json()
    assert info["model_version"] and "test_summary" in info


def test_security_headers(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "max-age" in r.headers["strict-transport-security"]
    assert r.headers["cache-control"] == "no-store"


def test_forecast_observed_anchor(client: TestClient) -> None:
    r = client.post("/api/v1/forecast", json={"city": "delhi"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["scenario"] == "single"
    assert d["anchor"]["tier"] == "observed"
    assert d["anchor"]["label"] == "Observed station reading, not your doorstep"
    assert d["anchor"]["station"] == "Test station, Delhi"
    assert d["origin"] == "2026-12-05T06:00:00"
    times = [h["time"] for h in d["hours"]]
    assert times[0] == "2026-12-05T10:00:00"
    assert all(0 <= h["p10"] <= h["p50"] <= h["p90"] <= 500 for h in d["hours"])
    assert d["clear_hour"]["best"]["mean_aqi"] <= d["clear_hour"]["worst"]["mean_aqi"]
    assert set(d["advice"]) >= {"runner", "child", "cpcb_health_statement", "category"}
    assert any("ODbL" in s for s in d["sources"])


def test_forecast_user_reading_and_none(client: TestClient) -> None:
    user = client.post("/api/v1/forecast", json={"city": "mumbai", "current_aqi": 150}).json()
    assert user["anchor"]["tier"] == "user" and user["scenario"] == "single"
    none = client.post("/api/v1/forecast", json={"city": "chennai"}).json()
    assert none["anchor"]["tier"] == "none" and none["scenario"] == "none"
    assert none["anchor"].get("value") is None  # never show a typical value as current AQI


def test_unvalidated_city_scenario_is_flagged(client: TestClient) -> None:
    d = client.post("/api/v1/forecast", json={"city": "pune"}).json()
    assert d["scenario"] == "none"
    assert d["reliability"]["validated"] is False
    assert "can't be produced" in d["reliability"]["note"]


@pytest.mark.parametrize(
    "body",
    [
        {"city": "atlantis"},
        {"city": "delhi", "current_aqi": 0},
        {"city": "delhi", "current_aqi": 501},
        {"city": "delhi", "extra": 1},
        {"city": "delhi", "duration_minutes": 5000},
    ],
)
def test_forecast_validation(client: TestClient, body: dict[str, object]) -> None:
    assert client.post("/api/v1/forecast", json=body).status_code == 422


def test_explain(client: TestClient) -> None:
    d = client.post("/api/v1/explain", json={"city": "delhi", "hour": "2026-12-05T18:00:00"}).json()
    assert len(d["drivers"]) == 7
    total = d["starting_point"] + d["average_adjustment"] + sum(x["points"] for x in d["drivers"])
    assert total == pytest.approx(d["prediction"], abs=1.0)
    assert d["lime"] is None
    assert len(d["strip"]) >= 20
    for x in d["drivers"]:
        assert "caused" not in x["sentence"] and "due to" not in x["sentence"]
    hi = client.post(
        "/api/v1/explain", json={"city": "delhi", "hour": "2026-12-05T18:00:00", "lang": "hi"}
    ).json()
    assert "AQI" in hi["drivers"][0]["sentence"]


def test_explain_lime_and_bad_hour(client: TestClient) -> None:
    d = client.post(
        "/api/v1/explain", json={"city": "delhi", "hour": "2026-12-05T18:00:00", "lime": True}
    ).json()
    assert d["lime"] is not None and len(d["lime"]) == 7
    bad = client.post("/api/v1/explain", json={"city": "delhi", "hour": "2027-01-01T00:00:00"})
    assert bad.status_code == 422


def run_and_commute(
    day: str, run_at: str = "07:00", commute_at: str = "09:00"
) -> dict[str, object]:
    return {
        "city": "delhi",
        "profile": "adult",
        "day": day,
        "activities": [
            {
                "activity": "run",
                "start": run_at,
                "minutes": 45,
                "movable": True,
                "earliest": "05:00",
                "latest": "21:00",
            },
            {"activity": "commute", "start": commute_at, "minutes": 60},
        ],
    }


def test_plan_tomorrow(client: TestClient) -> None:
    d = client.post("/api/v1/plan", json=run_and_commute("tomorrow")).json()
    assert d["day"] == "tomorrow"
    assert d["day_start"] == "2026-12-06T00:00:00"
    # The fake forecast's last hour is 18:00 tomorrow, so the window covers 19 hours.
    assert d["window_hours"] == 19
    assert d["budget_ug"] == pytest.approx(15 * 4.3 / 1000 * 19 * 60, rel=1e-3)
    assert d["before_pct"]["low"] <= d["before_pct"]["mid"] <= d["before_pct"]["high"]
    assert d["after_pct"]["mid"] <= d["before_pct"]["mid"]
    assert any("WHO" in a for a in d["assumptions"])
    moved = {s["index"] for s in d["suggestions"]}
    assert moved or d["alternatives"]  # either a better time, or an honest next-best
    for s in d["suggestions"]:
        assert s["to_start"].startswith("2026-12-06")
    for alt in d["alternatives"]:
        assert alt["alternative_pct"] >= alt["current_pct"]


def test_plan_today_uses_future_hours_only(client: TestClient) -> None:
    d = client.post("/api/v1/plan", json=run_and_commute("today", "18:00", "12:00")).json()
    assert d["day_start"] == "2026-12-05T10:00:00"  # next full hour after 09:30
    for s in d["suggestions"]:
        assert "2026-12-05T10:00:00" <= s["to_start"] < "2026-12-06T00:00:00"
    past = run_and_commute("today", "07:00", "12:00")
    r = client.post("/api/v1/plan", json=past)
    assert r.status_code == 422 and "outside" in r.json()["detail"]


def test_plan_outside_forecast_is_rejected(client: TestClient) -> None:
    late = run_and_commute("tomorrow", "20:00", "12:00")
    assert client.post("/api/v1/plan", json=late).status_code == 422


def test_plan_validation(client: TestClient) -> None:
    too_many = {
        "city": "delhi",
        "activities": [{"activity": "walk", "start": "07:00", "minutes": 30}] * 7,
    }
    assert client.post("/api/v1/plan", json=too_many).status_code == 422
    bad_time = {
        "city": "delhi",
        "activities": [{"activity": "walk", "start": "25:00", "minutes": 30}],
    }
    assert client.post("/api/v1/plan", json=bad_time).status_code == 422


def test_track_record(client: TestClient) -> None:
    d = client.get("/api/v1/track-record?city=delhi&date=2023-11-14").json()
    assert d["summary"]["label"].startswith("Historical backtest")
    assert d["series"]["hours"]
    assert client.get("/api/v1/track-record?city=delhi&date=2024-01-01").status_code == 422
    assert client.get("/api/v1/track-record?city=nowhere").status_code == 422
    assert "decision" in client.get("/api/v1/track-record").json()["summary"]


def test_upstream_failure_is_safe(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(city, client):  # type: ignore[no-untyped-def]
        raise live.UpstreamError("upstream unavailable: ConnectError")

    monkeypatch.setattr(api, "weather_forecast", broken)
    live.CACHE.clear()
    r = client.post("/api/v1/forecast", json={"city": "kolkata"})
    assert r.status_code == 503
    assert "temporarily unavailable" in r.json()["detail"]


def test_static_front_end(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200 and "<h1" in r.text
    assert client.get("/js/app.js").headers["content-type"].startswith("text/javascript")


def weather_payload() -> dict[str, list[object]]:
    df = fake_weather()
    out: dict[str, list[object]] = {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in df.index]}
    for v in WEATHER_VARS:
        out[v] = [round(float(x), 2) for x in df[v]]
    return out


def test_browser_weather_is_used(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(city, client):  # type: ignore[no-untyped-def]
        raise live.UpstreamError("upstream unavailable: HTTPStatusError")

    monkeypatch.setattr(api, "weather_forecast", broken)
    live.CACHE.clear()
    body = {"city": "kolkata", "weather": weather_payload()}
    r = client.post("/api/v1/forecast", json=body)
    assert r.status_code == 200, r.text
    hour = r.json()["hours"][3]["time"]
    e = client.post("/api/v1/explain", json={**body, "hour": hour})
    assert e.status_code == 200
    plan = {
        "city": "kolkata",
        "weather": body["weather"],
        "activities": [{"activity": "walk", "start": "18:00", "minutes": 30}],
    }
    assert client.post("/api/v1/plan", json=plan).status_code == 200


@pytest.mark.parametrize(
    ("field", "value"),
    [("temperature_2m", 999.0), ("relative_humidity_2m", -5.0), ("wind_direction_10m", 400.0)],
)
def test_browser_weather_is_validated(client: TestClient, field: str, value: float) -> None:
    w = weather_payload()
    w[field][5] = value
    assert client.post("/api/v1/forecast", json={"city": "delhi", "weather": w}).status_code == 422


def test_browser_weather_shape_is_validated(client: TestClient) -> None:
    w = weather_payload()
    w["cloud_cover"] = w["cloud_cover"][:-1]
    assert client.post("/api/v1/forecast", json={"city": "delhi", "weather": w}).status_code == 422
    w = weather_payload()
    w["time"] = list(reversed(w["time"]))
    assert client.post("/api/v1/forecast", json={"city": "delhi", "weather": w}).status_code == 422
    w = weather_payload()
    w["humidity"] = w.pop("relative_humidity_2m")
    assert client.post("/api/v1/forecast", json={"city": "delhi", "weather": w}).status_code == 422


def test_compare_all_cities(client: TestClient) -> None:
    w = weather_payload()
    r = client.post("/api/v1/compare", json={"weather": {"delhi": w, "pune": w}})
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["cities"]) == 9
    for c in d["cities"]:
        assert c["lowest"]["p50"] <= c["mean_24h"] <= c["highest"]["p50"]
        assert c["next"]["time"] == c["hours"][0]["time"]
    validated = [c for c in d["cities"] if c["validated"]]
    assert d["best"] == min(validated, key=lambda c: c["next"]["p50"])["key"]
    assert d["worst"] == max(validated, key=lambda c: c["next"]["p50"])["key"]
    bad = client.post("/api/v1/compare", json={"weather": {"atlantis": w}})
    assert bad.status_code == 422


def test_unusual_reading_flag(client: TestClient) -> None:
    low = client.post("/api/v1/forecast", json={"city": "delhi", "current_aqi": 11}).json()
    assert low["anchor"]["unusual"] is True
    usual = client.post("/api/v1/forecast", json={"city": "delhi", "current_aqi": 250}).json()
    assert usual["anchor"]["unusual"] is False


def test_track_record_insight_items(client: TestClient) -> None:
    items = client.get("/api/v1/track-record").json()["summary"]["insight_items"]
    keys = {i["key"] for i in items}
    assert {"best_worst", "lead_time", "weakest_category", "vs_seasonal"} <= keys
    for i in items:
        assert isinstance(i["params"], dict)


def test_forecast_prewarms_explanation(client: TestClient) -> None:
    import time

    client.post("/api/v1/forecast", json={"city": "delhi"})
    for _ in range(100):  # the SHAP work runs in the background after the response
        if any(k.startswith("shap:delhi:") for k in live.CACHE.entries):
            break
        time.sleep(0.1)
    assert any(k.startswith("shap:delhi:") for k in live.CACHE.entries)
