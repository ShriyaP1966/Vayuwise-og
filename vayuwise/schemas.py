"""Pydantic request and response models for the versioned API."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vayuwise.budget import Activity, Profile
from vayuwise.i18n import Lang


class CityKey(StrEnum):
    """Supported cities; kept identical to config.CITIES (checked by tests)."""

    DELHI = "delhi"
    MUMBAI = "mumbai"
    PUNE = "pune"
    BENGALURU = "bengaluru"
    HYDERABAD = "hyderabad"
    CHENNAI = "chennai"
    KOLKATA = "kolkata"
    LUCKNOW = "lucknow"
    AHMEDABAD = "ahmedabad"


AqiValue = Annotated[float, Field(ge=1, le=500, strict=True)]  # no bool or string coercion
HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class Strict(BaseModel):
    """Base request model: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


class AdviceProfile(StrEnum):
    """Groups that advice is written for."""

    RUNNER = "runner"
    COMMUTER = "commuter"
    CHILD = "child"
    ELDER = "elder"
    ASTHMA = "asthma"


# Plausible physical bounds for browser-supplied Open-Meteo values (None = missing).
WEATHER_BOUNDS: dict[str, tuple[float, float]] = {
    "temperature_2m": (-60, 60),
    "relative_humidity_2m": (0, 100),
    "dew_point_2m": (-80, 45),
    "precipitation": (-1, 500),
    "surface_pressure": (300, 1100),
    "cloud_cover": (0, 100),
    "wind_speed_10m": (0, 400),
    "wind_direction_10m": (0, 360),
    "shortwave_radiation": (-20, 1500),  # Open-Meteo reports small negatives at night
}
Series = Annotated[list[float | None], Field(min_length=24, max_length=168)]


class WeatherIn(Strict):
    """Hourly Open-Meteo forecast fetched by the visitor's browser (IST, naive timestamps)."""

    time: Annotated[list[datetime], Field(min_length=24, max_length=168)]
    temperature_2m: Series
    relative_humidity_2m: Series
    dew_point_2m: Series
    precipitation: Series
    surface_pressure: Series
    cloud_cover: Series
    wind_speed_10m: Series
    wind_direction_10m: Series
    shortwave_radiation: Series

    @model_validator(mode="after")
    def check(self) -> WeatherIn:
        """Reject weather with non-increasing times, unequal lengths or implausible values."""
        n = len(self.time)
        if any(b <= a for a, b in zip(self.time, self.time[1:], strict=False)):
            raise ValueError("weather times must increase")
        for name, (lo, hi) in WEATHER_BOUNDS.items():
            values = getattr(self, name)
            if len(values) != n:
                raise ValueError(f"{name} length differs from time")
            if any(v is not None and not lo <= v <= hi for v in values):
                raise ValueError(f"{name} outside plausible range")
        return self


class ForecastRequest(Strict):
    """Forecast request: city, optional current AQI, language, optional weather."""

    city: CityKey
    current_aqi: AqiValue | None = Field(
        default=None, description="Optional reading from CPCB or any app you trust."
    )
    lang: Lang = Lang.EN
    activity: Activity = Activity.WALK
    duration_minutes: Annotated[int, Field(ge=15, le=240)] = 60
    profile: AdviceProfile = AdviceProfile.RUNNER
    weather: WeatherIn | None = None


class ExplainRequest(Strict):
    """Explain request: city, target hour, optional reading, language, LIME flag."""

    city: CityKey
    hour: datetime = Field(description="Target hour (IST, naive ISO 8601).")
    current_aqi: AqiValue | None = None
    lang: Lang = Lang.EN
    lime: bool = False
    weather: WeatherIn | None = None


class ActivityIn(Strict):
    """One planned activity: type, start time, minutes and whether it can move."""

    activity: Activity
    start: HHMM
    minutes: Annotated[int, Field(ge=10, le=600)]
    movable: bool = False
    earliest: HHMM | None = None
    latest: HHMM | None = None


class PlanRequest(Strict):
    """Shwaas Budget request: city, day, up to 6 activities and a profile."""

    city: CityKey
    activities: Annotated[list[ActivityIn], Field(min_length=1, max_length=6)]
    current_aqi: AqiValue | None = None
    profile: Profile = Profile.ADULT
    lang: Lang = Lang.EN
    day: Literal["today", "tomorrow"] = "tomorrow"
    weather: WeatherIn | None = None


class AnchorOut(BaseModel):
    """Where the forecast's starting point came from, labelled with its source."""

    tier: str  # observed | user | none
    label: str
    value: float | None = None
    observed_at: datetime | None = None
    freshness_minutes: int | None = None
    source: str
    station: str | None = None
    station_distance_km: float | None = None
    n_stations: int | None = None
    unusual: bool = False  # a typed reading far outside this city's usual range for the month


class HourOut(BaseModel):
    """One forecast hour: median and 80% range."""

    time: datetime
    p10: float
    p50: float
    p90: float
    category: str


class WindowOut(BaseModel):
    """A time window and its mean forecast."""

    start: datetime
    end: datetime
    mean_aqi: float
    mean_low: float
    mean_high: float


class ClearHourOut(BaseModel):
    """The Clear Hour recommendation and how reliable it is."""

    activity: Activity
    duration_minutes: int
    best: WindowOut
    worst: WindowOut
    exposure_saving_pct: float
    band: str  # narrow | wide
    horizon_band: str
    width: float
    reliability_note: str


class Reliability(BaseModel):
    """How often the 80% range held in 2023 for this situation."""

    scenario: str
    validated: bool
    coverage_2023: float
    coverage_city: float
    mean_width_2023: float
    coverage_by_band: dict[str, float]
    note: str


class ForecastResponse(BaseModel):
    """Forecast response: hours, Clear Hour, advice, reliability and sources."""

    city: str
    city_name: str
    generated_at: datetime
    origin: datetime
    scenario: str
    anchor: AnchorOut
    hours: list[HourOut]
    reliability: Reliability
    clear_hour: ClearHourOut | None
    advice: dict[str, str]
    model_version: str
    sources: list[str]


class DriverOut(BaseModel):
    """One driver group's contribution in AQI points, with a plain sentence."""

    key: str
    name: str
    points: float
    sentence: str


class ExplainResponse(BaseModel):
    """Explanation for one hour: starting point, drivers and caveats."""

    city: str
    hour: datetime
    prediction: float
    starting_point: float
    starting_kind: str
    average_adjustment: float
    base_sentence: str
    drivers: list[DriverOut]
    strip: list[dict[str, float | str]]
    lime: list[DriverOut] | None
    note: str


class SuggestionOut(BaseModel):
    """A suggested new start time and the activity's share of the budget."""

    index: int
    activity: Activity
    from_start: datetime
    to_start: datetime
    activity_pct_before: float
    activity_pct_after: float


class AlternativeOut(BaseModel):
    """Next-best start for an activity already at its lowest-dose time."""

    index: int
    activity: Activity
    current_start: datetime
    current_pct: float
    alternative_start: datetime
    alternative_pct: float


class PlanResponse(BaseModel):
    """Shwaas Budget result: budget share before and after, suggestions, assumptions."""

    city: str
    day: str
    day_start: datetime
    window_end: datetime
    window_hours: float
    budget_ug: float
    before_pct: dict[str, float]
    after_pct: dict[str, float]
    suggestions: list[SuggestionOut]
    alternatives: list[AlternativeOut]
    assumptions: list[str]
    scenario: str


class CompareRequest(Strict):
    """Optional browser-fetched weather per city (see WeatherIn)."""

    weather: dict[CityKey, WeatherIn] = Field(default_factory=dict, max_length=9)


class CityCompare(BaseModel):
    """One city's summary in Compare."""

    key: str
    name: str
    scenario: str
    validated: bool
    next: HourOut
    lowest: HourOut
    highest: HourOut
    mean_24h: float
    hours: list[HourOut]


class CompareResponse(BaseModel):
    """All cities' summaries for Compare."""

    generated_at: datetime
    cities: list[CityCompare]
    best: str | None
    worst: str | None
