"""End-to-end checks against a running server (local container or the live URL).

    VAYUWISE_URL=http://127.0.0.1:7860 pytest tests/e2e

Needs `playwright` and `axe-playwright-python` (installed in CI's e2e job).
"""

import os

import httpx
import pytest

BASE = os.environ.get("VAYUWISE_URL", "http://127.0.0.1:7860").rstrip("/")
CITIES = [
    "delhi",
    "mumbai",
    "pune",
    "bengaluru",
    "hyderabad",
    "chennai",
    "kolkata",
    "lucknow",
    "ahmedabad",
]

playwright = pytest.importorskip("playwright.sync_api")
axe_mod = pytest.importorskip("axe_playwright_python.sync_playwright")


@pytest.fixture(scope="module")
def browser():  # type: ignore[no-untyped-def]
    with playwright.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def test_security_headers() -> None:
    r = httpx.get(BASE + "/", timeout=30)
    assert r.status_code == 200
    for h in (
        "content-security-policy",
        "x-content-type-options",
        "referrer-policy",
        "strict-transport-security",
    ):
        assert h in r.headers, h


WEATHER_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation",
    "surface_pressure",
    "cloud_cover",
    "wind_speed_10m",
    "wind_direction_10m",
    "shortwave_radiation",
]


def browser_weather(lat: float, lon: float) -> dict[str, object]:
    """Fetch weather the way the front end does (client-side Open-Meteo call)."""
    r = httpx.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(WEATHER_VARS),
            "timezone": "Asia/Kolkata",
            "past_days": 1,
            "forecast_days": 3,
        },
        timeout=30,
    )
    r.raise_for_status()
    hourly = r.json()["hourly"]
    return {"time": hourly["time"], **{v: hourly[v] for v in WEATHER_VARS}}


@pytest.mark.parametrize("city", CITIES)
def test_forecast_every_city(city: str) -> None:
    info = {c["key"]: c for c in httpx.get(BASE + "/api/v1/cities", timeout=60).json()}[city]
    body = {"city": city, "weather": browser_weather(info["lat"], info["lon"])}
    r = httpx.post(BASE + "/api/v1/forecast", json=body, timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["hours"], city
    assert data["anchor"]["tier"] in {"observed", "user", "none"}
    for h in data["hours"]:
        assert 0 <= h["p10"] <= h["p50"] <= h["p90"] <= 500


def test_page_flow_and_axe(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page(viewport={"width": 390, "height": 844})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE + "/#mumbai")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    assert page.locator("h1").count() == 1
    page.wait_for_selector("#clear-result p", timeout=30_000)
    page.wait_for_selector("#why-result .drivers", timeout=60_000)
    page.click("#budget-form button[type=submit]")
    page.wait_for_selector("#budget-result .meter", timeout=60_000)
    page.locator("#track").scroll_into_view_if_needed()
    page.wait_for_selector("#track-chart svg", timeout=60_000)
    page.click("#table-toggle")
    assert page.locator("#forecast-table-wrap table").is_visible()
    assert not errors, errors

    results = axe_mod.Axe().run(page)
    assert results.violations_count == 0, results.generate_report()

    page.click("#theme")
    results = axe_mod.Axe().run(page)
    assert results.violations_count == 0, results.generate_report()
    page.close()


def test_language_switch(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    page.goto(BASE + "/#pune")
    page.wait_for_selector("#forecast-chart svg, #forecast-summary:not(:empty)", timeout=60_000)
    page.select_option("#lang", "hi")
    playwright.expect(page.locator("html")).to_have_attribute("lang", "hi")
    assert "अगले 36 घंटे" in page.inner_text("#forecast-title")
    page.select_option("#lang", "en")
    page.close()


def test_user_reading_validation(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    page.goto(BASE + "/#chennai")
    page.wait_for_selector("#forecast-chart svg, #forecast-summary:not(:empty)", timeout=60_000)
    page.fill("#current-aqi", "900")
    page.click("#reading-form button[type=submit]")
    assert page.get_attribute("#current-aqi", "aria-invalid") == "true"
    page.fill("#current-aqi", "120")
    page.click("#reading-form button[type=submit]")
    playwright.expect(page.locator("#source-chip")).to_have_attribute(
        "data-tier", "user", timeout=60_000
    )
    page.close()


def test_offline_shows_saved_forecast(browser) -> None:  # type: ignore[no-untyped-def]
    context = browser.new_context()
    page = context.new_page()
    page.goto(BASE + "/#kolkata")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    context.route("**/api/v1/forecast", lambda route: route.abort())
    page.click("#reading-clear")  # triggers a new forecast request, which now fails
    playwright.expect(page.locator("#status")).to_contain_text("Offline", timeout=30_000)
    context.close()
