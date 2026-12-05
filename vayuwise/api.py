"""FastAPI app: versioned JSON API plus the static front end."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import mimetypes
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.concurrency import run_in_threadpool

from vayuwise import __version__
from vayuwise.aqi import category_for
from vayuwise.backtest import insight_items
from vayuwise.budget import (
    DAY_MINUTES,
    Dose,
    HourlyAir,
    PlanError,
    PlannedActivity,
    Profile,
    Suggestion,
    activity_dose,
    budget_ug,
    next_best,
    optimise,
    plan_dose,
)
from vayuwise.calibrate import band_of
from vayuwise.config import CITIES, MODEL_DIR, ROOT
from vayuwise.explain import DRIVER_ORDER, Explainer, HourExplanation
from vayuwise.features import Scenario
from vayuwise.forecast import Anchor, forecast_frame
from vayuwise.i18n import (
    ADVICE_PROFILES,
    CPCB_HEALTH,
    DRIVER_NAMES,
    Lang,
    advice,
    base_sentence,
    explain_sentence,
)
from vayuwise.live import (
    CACHE,
    CityObservation,
    UpstreamError,
    cpcb_feed,
    cpcb_observation,
    new_client,
    now_ist,
    parse_weather,
    probe_upstreams,
    weather_forecast,
)
from vayuwise.model import ForecastModel
from vayuwise.recommend import clear_hour
from vayuwise.schemas import (
    ActivityIn,
    AlternativeOut,
    AnchorOut,
    CityCompare,
    CityKey,
    ClearHourOut,
    CompareRequest,
    CompareResponse,
    DriverOut,
    ExplainRequest,
    ExplainResponse,
    ForecastRequest,
    ForecastResponse,
    HourOut,
    PlanRequest,
    PlanResponse,
    Reliability,
    SuggestionOut,
    WeatherIn,
    WindowOut,
)

log = logging.getLogger("vayuwise")
# Explicit types: some hosts map .js to text/plain, which breaks ES module loading.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")
WEB_DIR = ROOT / "web"
REPORTS = ROOT / "reports"
FORECAST_TTL = 10 * 60
MIN_VALIDATED_COVERAGE = 0.7  # city x scenario 2023 coverage needed to show a forecast
RATE_LIMIT = os.environ.get("VAYUWISE_RATE_LIMIT", "60/minute")
CORS_ORIGINS = [o for o in os.environ.get("VAYUWISE_CORS_ORIGINS", "").split(",") if o]

SOURCES = [
    "Forecast: Vayuwise model (LightGBM), trained on CPCB hourly AQI 2018-2021.",
    "Contains data derived from CPCB via Vonter/india-cpcb-aqi (ODbL).",
    "Weather data by Open-Meteo.com (CC BY 4.0).",
    "Current reading (when shown): CPCB station feed, airquality.cpcb.gov.in.",
]

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self' https://api.open-meteo.com; manifest-src 'self'; "
    "worker-src 'self'; base-uri 'none'; form-action 'self'; object-src 'none'; "
    "frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), camera=(), microphone=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}
MAX_BODY_BYTES = 512 * 1024  # largest real request (Compare, 9 cities of weather) is far smaller


@dataclass
class AppState:
    """Loaded model, explainer and 2023 metrics shared by every request."""

    model: ForecastModel
    explainer: Explainer
    metrics: dict[str, Any]


STATE: dict[str, Any] = {}


def state() -> AppState:
    """The loaded application state (available once startup has finished)."""
    st: AppState = STATE["app"]
    return st


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Load the model, build the SHAP explainer and open the HTTP client before serving."""
    model = ForecastModel.load(MODEL_DIR)
    metrics = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    explainer = Explainer(model)
    await run_in_threadpool(lambda: explainer.tree)  # warm-up: build SHAP explainer once
    STATE["app"] = AppState(model, explainer, metrics)
    STATE["client"] = new_client()
    # Prefetch the CPCB feed in the background so the first visitor does not wait on it.
    prefetch = asyncio.create_task(cpcb_feed(STATE["client"]))
    try:
        yield
    finally:
        prefetch.cancel()
        await STATE["client"].aclose()


limiter = Limiter(key_func=get_remote_address, default_limits=[RATE_LIMIT])
app = FastAPI(
    title="Vayuwise API",
    version=__version__,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    # No tracking: FastAPI's built-in OpenTelemetry hooks stay off.
    telemetry={"tracing": False, "metrics": False, "logs": False},
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
app.add_middleware(GZipMiddleware, minimum_size=500)
if CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )


@app.middleware("http")
async def limit_body(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Reject oversized or unsized POST bodies before they are read."""
    if request.method == "POST":
        size = request.headers.get("content-length")
        if size is None or not size.isdigit():
            return JSONResponse({"detail": "A Content-Length header is required."}, 411)
        if int(size) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "Request body is too large."}, 413)
    return await call_next(request)


@app.middleware("http")
async def headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Add security headers and the cache policy for each kind of path."""
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    path = request.url.path
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif path in ("/", "/index.html", "/sw.js") or path.endswith((".json", ".js", ".css")):
        # Revalidated on every load (cheap with ETags) so a redeploy is seen at once.
        response.headers["Cache-Control"] = "no-cache"
    elif path.startswith("/fonts/"):
        # Self-hosted font files never change in place; a new font gets a new file name.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        response.headers["Cache-Control"] = "public, max-age=86400"
    return response


@app.exception_handler(UpstreamError)
async def upstream_error(_: Request, exc: UpstreamError) -> JSONResponse:
    """Weather upstream failed: a retryable 503 without internal details."""
    return JSONResponse(
        {"detail": "Weather forecast is temporarily unavailable. Please retry."}, 503
    )


@app.exception_handler(RequestValidationError)
async def invalid_input(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Friendly 422: name the field and the rule, never echo the submitted value back."""
    parts = []
    for err in exc.errors()[:5]:
        where = ".".join(str(x) for x in err.get("loc", ()) if x not in ("body", "query"))
        parts.append(f"{where}: {err.get('msg', 'invalid value')}" if where else err.get("msg", ""))
    return JSONResponse({"detail": "Invalid input. " + "; ".join(parts)}, 422)


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception) -> JSONResponse:
    """Any other failure: log it, return a generic 500 without internal details."""
    log.exception("unhandled error", exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on our side."}, 500)


# --- Forecast core --------------------------------------------------------------------------


@dataclass
class ForecastResult:
    """One computed forecast: feature rows, quantiles and where its starting point came from."""

    rows: pd.DataFrame
    preds: pd.DataFrame
    scenario: Scenario
    origin: datetime
    anchor: Anchor | None
    observation: CityObservation | None
    generated_at: datetime


def weather_digest(weather: WeatherIn | None) -> str:
    """Short hash identifying browser-supplied weather in cache keys ('server' if none)."""
    if weather is None:
        return "server"
    return hashlib.sha256(weather.model_dump_json().encode()).hexdigest()[:16]


async def compute_forecast(
    city: str, current_aqi: float | None, weather_in: WeatherIn | None = None
) -> ForecastResult:
    """Cached forecast for (city, user reading); shared by forecast, explain and plan."""
    now = now_ist()
    key = f"forecast:{city}:{current_aqi}:{now:%Y%m%d%H}:{weather_digest(weather_in)}"

    async def load() -> ForecastResult:
        """Load from the upstream (called only on a cache miss)."""
        client = STATE["client"]
        c = CITIES[city]
        if weather_in is not None:  # fetched from Open-Meteo by the visitor's browser
            weather = parse_weather({"hourly": weather_in.model_dump(mode="json")})
        else:
            weather = await weather_forecast(c, client)
        observation = None
        if current_aqi is not None:
            anchor: Anchor | None = Anchor(current_aqi, now, "user", "Entered by you")
        else:
            observation = await cpcb_observation(c, client)
            anchor = (
                Anchor(observation.aqi, observation.observed_at, "observed", "CPCB station feed")
                if observation
                else None
            )
        rows, preds, scenario, origin = await run_in_threadpool(
            forecast_frame, city, now, anchor, weather, state().model
        )
        if rows.empty:
            raise UpstreamError("no forecast hours available")
        return ForecastResult(rows, preds, scenario, origin, anchor, observation, now)

    return await CACHE.get(key, FORECAST_TTL, load)


UNUSUAL_LOW, UNUSUAL_HIGH = 0.4, 2.5  # x the city's 2018-2021 mean for that month


def is_unusual(city: str, month: int, value: float) -> bool:
    """True when a typed reading is far from what is usual for the city and month."""
    clim = state().model.climatology
    usual = clim[(clim["city"] == city) & (clim["month"] == month)]["climatology"].mean()
    return bool(value < UNUSUAL_LOW * usual or value > UNUSUAL_HIGH * usual)


def anchor_out(res: ForecastResult) -> AnchorOut:
    """Describe the forecast's starting point (reading, station or none) for the response."""
    a, obs = res.anchor, res.observation
    if a is None or res.scenario is Scenario.NONE:
        return AnchorOut(
            tier="none",
            label="No current reading: forecast from weather, season and time of day only",
            source="Vayuwise model without a current reading",
        )
    fresh = int((res.generated_at - a.observed_at).total_seconds() // 60)
    if a.tier == "user":
        return AnchorOut(
            tier="user",
            label="Your reading (not verified by Vayuwise)",
            unusual=is_unusual(res.rows["city"].iloc[0], a.observed_at.month, a.value),
            value=a.value,
            observed_at=a.observed_at,
            freshness_minutes=max(fresh, 0),
            source=a.source,
        )
    assert obs is not None
    return AnchorOut(
        tier="observed",
        label="Observed station reading, not your doorstep",
        value=a.value,
        observed_at=a.observed_at,
        freshness_minutes=max(fresh, 0),
        source=f"CPCB: mean of {obs.n_stations} station(s) in {CITIES[obs.city].name}",
        station=obs.nearest.name,
        station_distance_km=obs.nearest.distance_km,
        n_stations=obs.n_stations,
    )


def reliability(city: str, scenario: Scenario) -> Reliability:
    """2023 backtest coverage for this scenario and city, and whether it passed validation."""
    m = state().metrics["scenarios"][scenario.value]
    cov_city = m["by_city"][city]["interval"]["coverage"]
    cov = m["overall"]["interval"]["coverage"]
    note = (
        f"In the 2023 backtest, the 80% band contained the observed AQI {cov:.0%} of the time "
        f"for this situation ({cov_city:.0%} in this city)."
    )
    validated = cov_city >= MIN_VALIDATED_COVERAGE
    if not validated:
        note = (
            f"A reliable forecast can't be produced for {CITIES[city].name} in this situation: "
            f"in the 2023 backtest the 80% band contained the observed AQI only {cov_city:.0%} "
            "of the time. Enter a current reading to get a validated forecast."
        )
    return Reliability(
        scenario=scenario.value,
        validated=validated,
        coverage_2023=cov,
        coverage_city=cov_city,
        mean_width_2023=m["overall"]["interval"]["mean_width"],
        coverage_by_band={k: v["interval"]["coverage"] for k, v in m["by_horizon_band"].items()},
        note=note,
    )


def _hour_times(rows: pd.DataFrame) -> list[datetime]:
    return [t.to_pydatetime() for t in rows["target_time"]]


@app.get("/api/v1/health")
async def health() -> dict[str, Any]:
    """Liveness and readiness: reports whether the model has finished loading."""
    return {"status": "ok", "model_loaded": "app" in STATE, "version": __version__}


@app.get("/api/v1/health/upstreams")
@limiter.limit("6/minute")
async def health_upstreams(request: Request) -> dict[str, str]:
    """Reachability of the fixed upstream data sources from this host."""
    return await probe_upstreams(STATE["client"])


@app.get("/api/v1/cities")
async def cities() -> list[dict[str, Any]]:
    """The 9 supported cities with names and coordinates."""
    return [{"key": c.key, "name": c.name, "lat": c.lat, "lon": c.lon} for c in CITIES.values()]


@app.get("/api/v1/model")
async def model_info() -> dict[str, Any]:
    """Model version, training dates and headline 2023 test metrics."""
    meta = state().model.meta
    return {
        k: meta[k]
        for k in (
            "model_version",
            "trained_at",
            "training_window",
            "calibration_window",
            "quantiles",
            "test_summary",
        )
    }


@app.post("/api/v1/forecast", response_model=ForecastResponse)
@limiter.limit(RATE_LIMIT)
async def forecast(request: Request, body: ForecastRequest) -> ForecastResponse:
    """36-hour forecast with 80% ranges, Clear Hour, advice and reliability for a city."""
    city = str(body.city.value)
    res = await compute_forecast(city, body.current_aqi, body.weather)
    prewarm_explanation(city, body.current_aqi, body.weather)
    p = res.preds
    times = _hour_times(res.rows)
    hours = [
        HourOut(
            time=t,
            p10=round(lo, 1),
            p50=round(mid, 1),
            p90=round(hi, 1),
            category=category_for(mid).key,
        )
        for t, lo, mid, hi in zip(times, p["p10"], p["p50"], p["p90"], strict=True)
    ]
    rel = reliability(city, res.scenario)
    ch = clear_hour(
        times, p["p10"].to_numpy(), p["p50"].to_numpy(), p["p90"].to_numpy(), body.duration_minutes
    )
    ch_out = None
    if ch is not None:
        width = ch.best.mean_high - ch.best.mean_low
        idx = times.index(ch.best.start)
        band = band_of(int(res.rows["horizon"].iloc[idx]))
        narrow = width <= rel.mean_width_2023
        reason = (
            f"Band about {width:.0f} AQI points wide. "
            + ("Narrower than usual for this situation. " if narrow else "Wider than usual. ")
            + f"For {band} hours ahead, the 2023 band coverage was "
            f"{rel.coverage_by_band[band]:.0%}."
        )
        ch_out = ClearHourOut(
            activity=body.activity,
            duration_minutes=body.duration_minutes,
            best=WindowOut(
                start=ch.best.start,
                end=ch.best.end,
                mean_aqi=ch.best.mean_aqi,
                mean_low=ch.best.mean_low,
                mean_high=ch.best.mean_high,
            ),
            worst=WindowOut(
                start=ch.worst.start,
                end=ch.worst.end,
                mean_aqi=ch.worst.mean_aqi,
                mean_low=ch.worst.mean_low,
                mean_high=ch.worst.mean_high,
            ),
            exposure_saving_pct=ch.exposure_saving_pct,
            band="narrow" if narrow else "wide",
            horizon_band=band,
            width=round(width, 1),
            reliability_note=reason,
        )
    cat = category_for(float(p["p50"].iloc[0])).key
    adv = {prof: advice(body.lang, prof, cat) for prof in ADVICE_PROFILES}
    adv["cpcb_health_statement"] = CPCB_HEALTH[body.lang][cat]
    adv["category"] = cat
    return ForecastResponse(
        city=city,
        city_name=CITIES[city].name,
        generated_at=res.generated_at,
        origin=res.origin,
        scenario=res.scenario.value,
        anchor=anchor_out(res),
        hours=hours,
        reliability=rel,
        clear_hour=ch_out,
        advice=adv,
        model_version=__version__,
        sources=SOURCES,
    )


# --- Explain --------------------------------------------------------------------------------


_BACKGROUND: set[asyncio.Task[Any]] = set()


def prewarm_explanation(city: str, current_aqi: float | None, weather_in: WeatherIn | None) -> None:
    """Start the 36-hour SHAP computation for a served forecast in the background.

    It fills the same cache entry /explain reads (same key, same lock), so the Why tab usually
    finds it ready; values are identical to computing on demand.
    """
    task = asyncio.create_task(shap_for(city, current_aqi, weather_in))
    _BACKGROUND.add(task)
    task.add_done_callback(_BACKGROUND.discard)
    task.add_done_callback(lambda t: t.cancelled() or t.exception())  # consume errors quietly


async def shap_for(
    city: str, current_aqi: float | None, weather_in: WeatherIn | None = None
) -> tuple[ForecastResult, list[HourExplanation]]:
    """Cached SHAP explanations for every hour of a forecast."""
    res = await compute_forecast(city, current_aqi, weather_in)
    key = (
        f"shap:{city}:{current_aqi}:{res.generated_at:%Y%m%d%H}:{res.origin:%Y%m%d%H}:"
        f"{weather_digest(weather_in)}"
    )

    async def load() -> list[HourExplanation]:
        """Load from the upstream (called only on a cache miss)."""
        return await run_in_threadpool(state().explainer.shap_hours, res.rows)

    return res, await CACHE.get(key, FORECAST_TTL, load)


@lru_cache(maxsize=1)
def lime_background() -> pd.DataFrame:
    """Background sample LIME perturbs around (committed, training years only)."""
    return pd.read_parquet(MODEL_DIR / "lime_background.parquet")


def _drivers(lang: Lang, contributions: dict[str, float]) -> list[DriverOut]:
    return [
        DriverOut(
            key=k,
            name=DRIVER_NAMES[lang][k],
            points=contributions[k],
            sentence=explain_sentence(lang, k, contributions[k]),
        )
        for k in sorted(DRIVER_ORDER, key=lambda d: -abs(contributions[d]))
    ]


@app.post("/api/v1/explain", response_model=ExplainResponse)
@limiter.limit(RATE_LIMIT)
async def explain(request: Request, body: ExplainRequest) -> ExplainResponse:
    """Why the forecast for one hour is what it is: SHAP drivers, optional LIME view."""
    city = str(body.city.value)
    res, hours = await shap_for(city, body.current_aqi, body.weather)
    target = pd.Timestamp(body.hour).floor("h")
    idx = [i for i, h in enumerate(hours) if h.target_time == target]
    if not idx:
        raise HTTPException(422, "hour is outside the current forecast")
    h = hours[idx[0]]
    lime_out = None
    if body.lime:
        row = res.rows.iloc[[idx[0]]]
        weights = await run_in_threadpool(state().explainer.lime_hour, row, lime_background())
        lime_out = _drivers(body.lang, weights)
    strip = [{"time": x.target_time.isoformat(), **x.drivers} for x in hours]
    return ExplainResponse(
        city=city,
        hour=h.target_time.to_pydatetime(),
        prediction=h.prediction,
        starting_point=h.starting_point,
        starting_kind=h.starting_kind,
        average_adjustment=h.average_adjustment,
        base_sentence=base_sentence(
            body.lang, h.starting_kind, h.starting_point, h.average_adjustment
        ),
        drivers=_drivers(body.lang, h.drivers),
        strip=strip,
        lime=lime_out,
        note=(
            "These show how the model used its inputs (SHAP values on the median forecast), "
            "not physical causes. LIME is a second method; differences between the two are not "
            "a measure of forecast uncertainty."
        ),
    )


# --- Shwaas Budget ---------------------------------------------------------------------------


def _at(day_start: datetime, hhmm: str) -> datetime:
    hh, mm = (int(x) for x in hhmm.split(":"))
    t = day_start.replace(hour=hh, minute=mm)
    return t if t >= day_start else t + timedelta(days=1)


def to_planned(item: ActivityIn, day_start: datetime) -> PlannedActivity:
    """Convert a requested activity (clock times) into a dated planned activity."""
    start = _at(day_start, item.start)
    earliest = _at(day_start, item.earliest) if item.earliest else None
    latest = _at(day_start, item.latest) if item.latest else None
    if earliest and latest and latest < earliest:
        latest = None
    return PlannedActivity(item.activity, start, item.minutes, item.movable, earliest, latest)


def clip_to_day(item: PlannedActivity, day_end: datetime) -> PlannedActivity:
    """Count only the part of an activity inside the 24-hour planning window."""
    minutes = min(item.minutes, int((day_end - item.start).total_seconds() // 60))
    latest = item.latest
    if latest is not None and latest + timedelta(minutes=minutes) > day_end:
        latest = day_end - timedelta(minutes=minutes)
    return replace(item, minutes=minutes, latest=latest)


# Friendly Shwaas Budget errors, naming the hours the forecast covers for the chosen day.
DAY_WORDS: dict[str, dict[str, str]] = {
    "en": {"today": "today", "tomorrow": "tomorrow"},
    "hi": {"today": "आज", "tomorrow": "कल"},
    "mr": {"today": "आज", "tomorrow": "उद्या"},
}
PLAN_NO_HOURS = {
    "en": "The forecast does not cover {day} yet. Please choose the other day.",
    "hi": "पूर्वानुमान अभी {day} को कवर नहीं करता। कृपया दूसरा दिन चुनें।",
    "mr": "अंदाज अजून {day} ला व्यापत नाही. कृपया दुसरा दिवस निवडा.",
}
PLAN_OUTSIDE = {
    "en": (
        "An activity at {time} is outside the forecast. For {day} the forecast covers "
        "{start} to {end}, so please choose times in that range."
    ),
    "hi": (
        "{time} बजे की गतिविधि पूर्वानुमान के बाहर है। {day} के लिए पूर्वानुमान {start} से "
        "{end} तक है, इसलिए कृपया इसी दायरे में समय चुनें।"
    ),
    "mr": (
        "{time} वाजताची क्रिया अंदाजाच्या बाहेर आहे. {day} साठी अंदाज {start} ते {end} "
        "पर्यंत आहे, म्हणून कृपया या वेळेतच वेळ निवडा."
    ),
}


def _clock(t: datetime, midnight: datetime) -> str:
    """HH:MM within the planned day; the following midnight reads 24:00."""
    return "24:00" if t >= midnight + timedelta(days=1) else f"{t:%H:%M}"


def _plan_window(
    now: datetime, air: HourlyAir, day: str, lang: str
) -> tuple[datetime, datetime, datetime]:
    """Midnight, start and end of the selected day, limited to future hours the forecast covers.

    "Today" and "tomorrow" are calendar days in IST counted from `now`, not from the first
    forecast hour (which is already tomorrow between 23:00 and midnight).
    """
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    midnight = today + timedelta(days=1 if day == "tomorrow" else 0)
    window_start = max(midnight, air.start)
    window_end = min(midnight + timedelta(days=1), air.end)
    if window_end - window_start < timedelta(hours=1):
        raise HTTPException(422, PLAN_NO_HOURS[lang].format(day=DAY_WORDS[lang][day]))
    return midnight, window_start, window_end


def _plan_items(
    activities: list[ActivityIn],
    midnight: datetime,
    window_start: datetime,
    window_end: datetime,
    outside_message: Callable[[datetime], str],
) -> list[PlannedActivity]:
    """Convert requested activities, rejecting starts outside the window and clipping to it."""
    items = []
    for a in activities:
        item = to_planned(a, midnight)
        if item.start < window_start or item.start >= window_end:
            raise HTTPException(422, outside_message(item.start))
        item = clip_to_day(item, window_end)
        if item.movable:  # keep every candidate start inside the selected day
            last = window_end - timedelta(minutes=item.minutes)
            earliest = max(item.earliest or window_start, window_start)
            latest = min(item.latest or last, last)
            item = replace(item, earliest=earliest, latest=latest)
        items.append(item)
    return items


def _alternatives(
    after_items: list[PlannedActivity],
    sugg: list[Suggestion],
    air: HourlyAir,
    profile: Profile,
) -> list[tuple[int, PlannedActivity, float, tuple[datetime, float]]]:
    """Next-best start for each movable activity the optimiser left in place."""
    conc = {k: air.minute_pm25(k) for k in ("p10", "p50", "p90")}
    out = []
    for i, item in enumerate(after_items):
        if not item.movable or any(s.index == i for s in sugg):
            continue
        alt = next_best(i, after_items, air, profile)
        if alt is not None:
            out.append((i, item, activity_dose(item, air, profile, conc).mid, alt))
    return out


@app.post("/api/v1/plan", response_model=PlanResponse)
@limiter.limit(RATE_LIMIT)
async def plan(request: Request, body: PlanRequest) -> PlanResponse:
    """Dose of a day's activities against a clean-air budget, with better start times."""
    city = str(body.city.value)
    res = await compute_forecast(city, body.current_aqi, body.weather)
    times = _hour_times(res.rows)
    air = HourlyAir(
        times[0],
        res.preds["p10"].to_numpy(),
        res.preds["p50"].to_numpy(),
        res.preds["p90"].to_numpy(),
    )
    lang = body.lang.value
    midnight, window_start, window_end = _plan_window(now_ist(), air, body.day, lang)
    minutes = int((window_end - window_start).total_seconds() // 60)

    def outside(start: datetime) -> str:
        return PLAN_OUTSIDE[lang].format(
            time=f"{start:%H:%M}",
            day=DAY_WORDS[lang][body.day],
            start=_clock(window_start, midnight),
            end=_clock(window_end, midnight),
        )

    items = _plan_items(body.activities, midnight, window_start, window_end, outside)
    profile: Profile = body.profile
    ref = budget_ug(profile) * minutes / DAY_MINUTES
    try:
        before = plan_dose(items, air, profile, window_start, minutes)
        after_items, sugg = optimise(items, air, profile)
        after = plan_dose(after_items, air, profile, window_start, minutes)
        alternatives = _alternatives(after_items, sugg, air, profile)
    except PlanError as exc:
        raise HTTPException(422, str(exc)) from exc

    def pct(v: float) -> float:
        return round(100 * v / budget_ug(profile), 1)

    def band(d: Dose) -> dict[str, float]:
        return {
            k: round(100 * v / ref, 1)
            for k, v in zip(("low", "mid", "high"), _tuple(d), strict=True)
        }

    return PlanResponse(
        city=city,
        day=body.day,
        day_start=window_start,
        window_end=window_end,
        window_hours=round(minutes / 60, 1),
        budget_ug=round(ref, 1),
        before_pct=band(before),
        after_pct=band(after),
        suggestions=[
            SuggestionOut(
                index=s.index,
                activity=s.activity,
                from_start=s.original_start,
                to_start=s.suggested_start,
                activity_pct_before=pct(s.dose_before),
                activity_pct_after=pct(s.dose_after),
            )
            for s in sugg
        ],
        alternatives=[
            AlternativeOut(
                index=i,
                activity=item.activity,
                current_start=item.start,
                current_pct=pct(cur),
                alternative_start=alt[0],
                alternative_pct=pct(alt[1]),
            )
            for i, item, cur, alt in alternatives
        ],
        assumptions=[
            "PM2.5-equivalent: forecast AQI converted by inverting the CPCB PM2.5 breakpoints "
            "(assumes PM2.5 is the dominant pollutant).",
            "Breathing rates: US EPA Exposure Factors Handbook (2011), Table 6-2 means.",
            "Budget: rest breathing air at the WHO 2021 24-hour PM2.5 guideline (15 ug/m3), "
            "for the same hours as the plan.",
            "Indoor air is not modelled; unlisted time counts as rest in outdoor city air.",
            "A planning aid, not a measure of personal exposure or medical advice.",
        ],
        scenario=res.scenario.value,
    )


def _tuple(d: Dose) -> tuple[float, float, float]:
    return (d.low, d.mid, d.high)


# --- Compare --------------------------------------------------------------------------------


def _hour(t: datetime, lo: float, mid: float, hi: float) -> HourOut:
    return HourOut(
        time=t,
        p10=round(lo, 1),
        p50=round(mid, 1),
        p90=round(hi, 1),
        category=category_for(mid).key,
    )


@app.post("/api/v1/compare", response_model=CompareResponse)
@limiter.limit(RATE_LIMIT)
async def compare(request: Request, body: CompareRequest) -> CompareResponse:
    """All 9 cities in one request (each city's forecast is cached as usual)."""
    keys = list(CITIES)
    results = await asyncio.gather(
        *(compute_forecast(k, None, body.weather.get(CityKey(k))) for k in keys),
        return_exceptions=True,
    )
    out = []
    for key, res in zip(keys, results, strict=True):
        if isinstance(res, BaseException):
            continue
        p = res.preds
        hours = [
            _hour(t, lo, mid, hi)
            for t, lo, mid, hi in zip(
                _hour_times(res.rows), p["p10"], p["p50"], p["p90"], strict=True
            )
        ]
        day = hours[:24]
        out.append(
            CityCompare(
                key=key,
                name=CITIES[key].name,
                scenario=res.scenario.value,
                validated=reliability(key, res.scenario).validated,
                next=hours[0],
                lowest=min(day, key=lambda h: h.p50),
                highest=max(day, key=lambda h: h.p50),
                mean_24h=round(sum(h.p50 for h in day) / len(day), 1),
                hours=hours,
            )
        )
    if not out:
        raise UpstreamError("no forecasts available")
    ranked = sorted((c for c in out if c.validated), key=lambda c: c.next.p50)
    return CompareResponse(
        generated_at=now_ist(),
        cities=out,
        best=ranked[0].key if ranked else None,
        worst=ranked[-1].key if ranked else None,
    )


# --- Track record ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def backtest_summary() -> dict[str, Any]:
    """The committed 2023 backtest summary (reports/backtest.json)."""
    data: dict[str, Any] = json.loads((REPORTS / "backtest.json").read_text(encoding="utf-8"))
    return data


@lru_cache(maxsize=16)
def backtest_series(city: str) -> dict[str, Any]:
    """One city's daily 2023 forecasts vs observations (reports/backtest/<city>.json)."""
    data: dict[str, Any] = json.loads(
        (REPORTS / "backtest" / f"{city}.json").read_text(encoding="utf-8")
    )
    return data


@app.get("/api/v1/track-record")
@limiter.limit(RATE_LIMIT)
async def track_record(
    request: Request,
    city: Annotated[str | None, Query(pattern=r"^[a-z]{3,12}$")] = None,
    day: Annotated[date | None, Query(alias="date")] = None,
) -> dict[str, Any]:
    """Track Record: summary, insights and, if asked, one city's 2023 day."""
    summary = {**backtest_summary(), "insight_items": insight_items(state().metrics)}
    out: dict[str, Any] = {"summary": summary}
    if city is not None:
        if city not in CITIES:
            raise HTTPException(422, "unknown city")
        series = backtest_series(city)
        d = (day or date(2023, 11, 14)).isoformat()
        if not d.startswith("2023-"):
            raise HTTPException(422, "date must be within the 2023 backtest")
        out["series"] = {
            "city": city,
            "date": d,
            "origin": series["origin"],
            "scenario": series["scenario"],
            "hours": series["days"].get(d, []),
        }
    return out


# Static front end (mounted last so /api routes take precedence).
if Path(WEB_DIR).is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

_ = np  # numpy is used by downstream modules; keep import explicit for type checkers
