"""End-to-end checks against a running server (local container or the live URL).

    VAYUWISE_URL=http://127.0.0.1:7860 pytest tests/e2e

Needs `playwright` and `axe-playwright-python` (installed in CI's e2e job).
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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
TABS = ["", "forecast", "why", "budget", "compare", "track", "health", "about"]
FOOTER_PAGES = ["faq", "help", "privacy", "terms"]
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
# Names, acronyms and proper nouns that legitimately stay in Latin script.
ALLOWED_LATIN = re.compile(
    r"Vayuwise|LightGBM|CPCB|Open-Meteo|GitHub|SHAP|LIME|PromptWars|UDTech|Exposure Factors|ODbL|"
    r"CC BY|india-cpcb|Vonter|WhatsApp|MIT|airquality|open-meteo|LinkedIn|Instagram|EPA|WHO|"
    r"DPCC|IITM|MPCB|KSPCB|TSPCB|WBPCB|UPPCB|GPCB|TNPCB|Colony|Road|Nagar|Marg|Station|Delhi|Pune|"
    r"Mumbai|Chennai|Kolkata|Lucknow|Hyderabad|Ahmedabad|Bengaluru|Bangalore|English|PDF|CSV|\.ics"
)

playwright = pytest.importorskip("playwright.sync_api")
axe_mod = pytest.importorskip("axe_playwright_python.sync_playwright")


# Open-Meteo is mocked with a real recorded day so CI never depends on a rate-limited upstream.
# Set VAYUWISE_LIVE_WEATHER=1 to let the browser call Open-Meteo (live smoke test).
LIVE_WEATHER = os.environ.get("VAYUWISE_LIVE_WEATHER") == "1"
WEATHER_DAY = json.loads(
    (Path(__file__).parent.parent / "fixtures" / "weather_day.json").read_text(encoding="utf-8")
)["hourly"]
IST = timezone(timedelta(hours=5, minutes=30))


def fixture_weather() -> dict[str, object]:
    """Yesterday to +2 days (IST), like the app's request, repeating the recorded day."""
    start = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    start -= timedelta(days=1)
    hours = [start + timedelta(hours=i) for i in range(24 * 4)]
    out: dict[str, object] = {"time": [f"{t:%Y-%m-%dT%H:%M}" for t in hours]}
    for v in WEATHER_VARS:
        out[v] = [WEATHER_DAY[v][t.hour] for t in hours]
    return out


def _fulfil_open_meteo(route) -> None:  # type: ignore[no-untyped-def]
    query = parse_qs(urlparse(route.request.url).query)
    n = len(query.get("latitude", [""])[0].split(","))
    item = {"hourly": fixture_weather()}
    body = json.dumps(item if n == 1 else [item] * n)
    route.fulfill(status=200, content_type="application/json", body=body)


class MockedBrowser:
    """Browser whose pages answer Open-Meteo requests from the fixture."""

    def __init__(self, browser) -> None:  # type: ignore[no-untyped-def]
        self._browser = browser

    def new_context(self, **kwargs):  # type: ignore[no-untyped-def]
        context = self._browser.new_context(**kwargs)
        if not LIVE_WEATHER:
            context.route("https://api.open-meteo.com/**", _fulfil_open_meteo)
        return context

    def new_page(self, **kwargs):  # type: ignore[no-untyped-def]
        context = self.new_context(**kwargs)
        page = context.new_page()
        page.on("close", lambda _: context.close())
        return page


@pytest.fixture(scope="module")
def browser():  # type: ignore[no-untyped-def]
    with playwright.sync_playwright() as p:
        b = p.chromium.launch()
        yield MockedBrowser(b)
        b.close()


def submit_budget(page) -> None:  # type: ignore[no-untyped-def]
    """Submit the default Shwaas Budget plan and wait for its result.

    Known limitation: overnight (until the 06:00 forecast run) the forecast does not yet
    cover tomorrow's daytime, so the default Tomorrow plan is refused with a message.
    The test then checks that message and plans the hours still ahead today instead.
    """
    page.click("#budget-form button[type=submit]")
    page.wait_for_selector("#budget-result .meter, #budget-result .note", timeout=60_000)
    if page.locator("#budget-result .meter").count() == 0:
        assert page.inner_text("#budget-result").strip()  # a message, never a blank box
        page.check('#budget-form input[name=day][value="today"]')
        page.click("#budget-form button[type=submit]")
        page.wait_for_selector("#budget-result .meter", timeout=60_000)


def browser_weather(lat: float, lon: float) -> dict[str, object]:
    """Weather as the front end sends it: the fixture, or Open-Meteo in live mode."""
    if not LIVE_WEATHER:
        return fixture_weather()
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


def test_security_headers() -> None:
    r = httpx.get(BASE + "/", timeout=60)
    assert r.status_code == 200
    for h in (
        "content-security-policy",
        "x-content-type-options",
        "referrer-policy",
        "strict-transport-security",
    ):
        assert h in r.headers, h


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


def visit(page, route: str, city: str = "mumbai") -> None:  # type: ignore[no-untyped-def]
    page.goto(f"{BASE}/#/{route}?city={city}")
    page.wait_for_selector("html[data-ready]", timeout=90_000)
    page.wait_for_selector(f'.page[data-page="{route or "home"}"]:not([hidden])', timeout=60_000)


def test_tabs_routing_and_flows(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    visit(page, "")
    page.wait_for_selector("#preview-chart svg", timeout=90_000)
    for route in TABS[1:]:
        page.click(f'.tabs a[data-route="{route}"]')
        page.wait_for_selector(f'.page[data-page="{route}"]:not([hidden])')
        assert page.get_attribute(f'.tabs a[data-route="{route}"]', "aria-current") == "page"
        assert page.evaluate("document.activeElement.classList.contains('page-h1')")
        assert "Vayuwise" in page.title()
    visit(page, "forecast")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    assert page.locator("#chart-legend span").count() == 4
    page.click("#table-toggle")
    assert page.locator("#forecast-table-wrap table").is_visible()
    visit(page, "why")
    page.wait_for_selector("#why-result .drivers", timeout=60_000)
    page.wait_for_selector("#why-strip .strip-grid")
    page.click("#how-we-know summary")
    assert len(page.inner_text("#how-we-know")) > 400
    visit(page, "budget")
    page.click("#assumptions summary")
    assert page.locator("#assumptions li").count() == 6
    submit_budget(page)
    assert "%" in page.inner_text("#budget-result")
    visit(page, "compare")
    page.wait_for_selector("#compare-grid .city-card", timeout=90_000)
    assert page.locator("#compare-grid .city-card").count() == 9
    visit(page, "track")
    page.wait_for_selector("#track-chart svg", timeout=60_000)
    page.wait_for_selector("#cal-chart svg")
    page.wait_for_selector("#err-chart svg")
    assert page.locator("#track-insights li").count() >= 4
    for route in FOOTER_PAGES:
        visit(page, route)
    page.goto(f"{BASE}/#/nowhere")
    page.wait_for_selector('.page[data-page="notfound"]:not([hidden])')
    assert not errors, errors
    page.close()


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
def test_axe_every_tab(browser, lang: str) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    visit(page, "forecast")
    page.select_option("#lang", lang)
    playwright.expect(page.locator("html")).to_have_attribute("lang", lang)
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    for route in TABS + FOOTER_PAGES:
        visit(page, route)
        page.wait_for_timeout(1500)
        results = axe_mod.Axe().run(page)
        assert results.violations_count == 0, (lang, route, results.generate_report())
    page.click("#theme")
    visit(page, "forecast")
    results = axe_mod.Axe().run(page)
    assert results.violations_count == 0, results.generate_report()
    page.select_option("#lang", "en")
    page.close()


@pytest.mark.parametrize("lang", ["hi", "mr"])
def test_no_english_left_in_translations(browser, lang: str) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    visit(page, "forecast", "pune")
    page.select_option("#lang", lang)
    playwright.expect(page.locator("html")).to_have_attribute("lang", lang)
    for route in ["", "forecast", "why", "budget", "track", "health", "faq", "privacy"]:
        visit(page, route, "pune")
        page.wait_for_timeout(3000)
        if route == "budget":
            submit_budget(page)
        text = page.inner_text("main")
        runs = [
            m
            for m in re.findall(r"[A-Za-z][A-Za-z ,'()-]{14,}", text)
            if not ALLOWED_LATIN.search(m)
        ]
        assert not runs, (lang, route, runs[:5])
    page.select_option("#lang", "en")
    page.close()


def test_read_aloud_toggles_and_stops(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    visit(page, "forecast")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    speak = page.locator("#speak")
    if not speak.is_visible() or page.evaluate("speechSynthesis.getVoices().length") == 0:
        pytest.skip("no speech voices in this browser (e.g. headless Linux in CI)")
    speak.click()
    playwright.expect(speak).to_have_attribute("aria-pressed", "true")
    assert page.locator("#speak-pause").is_visible()
    speak.click()
    playwright.expect(speak).to_have_attribute("aria-pressed", "false")
    speak.click()
    playwright.expect(speak).to_have_attribute("aria-pressed", "true")
    page.click('.tabs a[data-route="why"]')  # leaving the page must stop reading
    visit(page, "forecast")
    playwright.expect(speak).to_have_attribute("aria-pressed", "false")
    page.close()


def test_user_reading_and_unusual_note(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    visit(page, "forecast", "delhi")
    page.wait_for_selector("#forecast-chart svg, #forecast-summary:not(:empty)", timeout=60_000)
    page.fill("#current-aqi", "900")
    page.click("#reading-form button[type=submit]")
    assert page.get_attribute("#current-aqi", "aria-invalid") == "true"
    page.fill("#current-aqi", "11")
    page.click("#reading-form button[type=submit]")
    playwright.expect(page.locator("#source-chip")).to_have_attribute(
        "data-tier", "user", timeout=60_000
    )
    playwright.expect(page.locator("#unusual-note")).to_be_visible()
    assert "aqi=11" in page.url  # the reading follows across tabs via the URL only
    page.click('.tabs a[data-route="budget"]')
    playwright.expect(page).to_have_url(re.compile(r"#/budget\?.*aqi=11"))
    stored = page.evaluate("JSON.stringify(Object.entries(localStorage))")
    assert '\\"tier\\":\\"user' not in stored and "aqi=11" not in stored
    page.close()


def test_mobile_menu_and_no_horizontal_scroll(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page(viewport={"width": 360, "height": 780})
    for route in TABS + FOOTER_PAGES:
        visit(page, route)
        page.wait_for_timeout(800)
        assert page.evaluate("document.documentElement.scrollWidth") <= 360, route
    assert not page.locator(".tabs").is_visible()
    page.click("#menu-toggle")
    assert page.locator(".tabs").is_visible()
    assert page.get_attribute("#menu-toggle", "aria-expanded") == "true"
    page.close()


def test_offline_shows_saved_forecast(browser) -> None:  # type: ignore[no-untyped-def]
    context = browser.new_context()
    page = context.new_page()
    visit(page, "forecast", "kolkata")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    context.route("**/api/v1/forecast", lambda route: route.abort())
    page.click("#reading-clear")  # triggers a new forecast request, which now fails
    playwright.expect(page.locator("#status")).to_contain_text("Offline", timeout=30_000)
    context.close()


def test_needs_reading_panel_where_no_reading_forecast_is_unreliable(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    visit(page, "forecast", "pune")
    page.wait_for_selector("#forecast-chart svg, #needs-reading:not([hidden])", timeout=90_000)
    if page.get_attribute("#source-chip", "data-tier") != "none":
        page.close()
        pytest.skip("a live reading is available here, so Pune gets a forecast")
    playwright.expect(page.locator("#needs-reading")).to_be_visible()
    assert "Pune" in page.inner_text("#needs-title")
    page.click("#needs-go")
    assert page.evaluate("document.activeElement.id") == "current-aqi"
    page.fill("#current-aqi", "120")
    page.click("#reading-form button[type=submit]")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    assert page.locator("#needs-reading").is_hidden()
    page.close()


# --- Accessibility details axe cannot see -------------------------------------------------


def test_skip_link_is_first_and_moves_focus_to_main(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    page.goto(f"{BASE}/#/forecast?city=pune")
    page.wait_for_selector("html[data-ready]", timeout=90_000)
    page.evaluate("document.activeElement.blur()")
    page.locator("body").focus()
    first = page.evaluate(
        """() => [...document.querySelectorAll('a[href], button, select, input, [tabindex]')]
             .find(e => e.tabIndex >= 0 && !e.closest('[hidden]')).className"""
    )
    assert first == "skip-link"
    page.locator(".skip-link").focus()
    assert page.locator(".skip-link").bounding_box()["y"] >= 0  # shown on focus
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none"
    page.keyboard.press("Enter")
    assert page.evaluate("location.hash") == "#/forecast?city=pune"  # stays on the page
    assert page.evaluate("document.activeElement.id") == "forecast-h1"
    page.close()


CONTROLS = (
    "button:visible, select:visible, .tabs a:visible, summary:visible, "
    "input:not([type=checkbox]):not([type=radio]):visible, "
    "label:has(> input[type=checkbox]):visible, label:has(> input[type=radio]):visible"
)


def test_controls_have_visible_focus_and_44px_targets(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    for route in ("forecast", "why", "budget", "compare", "track", "faq"):
        visit(page, route)
        page.wait_for_timeout(800)
        controls = page.locator(
            f'.page[data-page="{route}"] :is({CONTROLS}), header :is({CONTROLS})'
        )
        assert controls.count() > 0, route
        for i in range(controls.count()):
            c = controls.nth(i)
            box = c.bounding_box()
            if box is None:
                continue
            assert box["height"] >= 44 - 0.5, (route, c.evaluate("e => e.outerHTML.slice(0, 120)"))
            outline = c.evaluate(
                """e => { const f = e.matches('label') ? e.querySelector('input') : e;
                          f.focus(); return getComputedStyle(f).outlineStyle; }"""
            )
            assert outline != "none", (route, c.evaluate("e => e.outerHTML.slice(0, 120)"))
    page.close()


def test_reduced_motion_is_honoured(browser) -> None:  # type: ignore[no-untyped-def]
    context = browser.new_context(reduced_motion="reduce")
    page = context.new_page()
    visit(page, "forecast")
    moving = page.evaluate("""() => [...document.querySelectorAll('*')].filter(e => {
             const s = getComputedStyle(e);
             return s.animationName !== 'none' || parseFloat(s.transitionDuration) > 0;
           }).length""")
    assert moving == 0
    context.close()


def test_200_percent_zoom_keeps_all_content(browser) -> None:  # type: ignore[no-untyped-def]
    # A 1280 px window at 200% zoom lays out like a 640 px viewport.
    page = browser.new_page(viewport={"width": 640, "height": 450})
    for route in TABS + FOOTER_PAGES:
        visit(page, route)
        page.wait_for_timeout(500)
        assert page.evaluate("document.documentElement.scrollWidth") <= 640, route
    page.close()


def test_chart_has_text_alternative_and_data_table(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    visit(page, "forecast", "delhi")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    assert page.get_attribute("#forecast-chart svg", "role") == "img"
    assert len(page.get_attribute("#forecast-chart svg", "aria-label") or "") > 20
    playwright.expect(page.locator("#forecast-summary")).not_to_be_empty()
    page.click("#table-toggle")
    assert page.get_attribute("#table-toggle", "aria-expanded") == "true"
    table = page.locator("#forecast-table-wrap table")
    playwright.expect(table.locator("caption")).not_to_be_empty()
    assert table.locator("tbody tr").count() >= 24
    assert table.locator("th[scope=col]").count() >= 3
    page.close()


def test_categories_are_named_not_only_coloured(browser) -> None:  # type: ignore[no-untyped-def]
    page = browser.new_page()
    visit(page, "forecast", "delhi")
    page.wait_for_selector("#forecast-chart svg", timeout=60_000)
    text = page.locator("#legend").inner_text() + page.locator("#chart-legend").inner_text()
    for name in ("Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"):
        assert name in text
    page.close()
