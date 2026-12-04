"""Pydantic request and response models for the versioned API."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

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


AqiValue = Annotated[float, Field(ge=1, le=500)]
HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdviceProfile(StrEnum):
    RUNNER = "runner"
    COMMUTER = "commuter"
    CHILD = "child"
    ELDER = "elder"
    ASTHMA = "asthma"


class ForecastRequest(Strict):
    city: CityKey
    current_aqi: AqiValue | None = Field(
        default=None, description="Optional reading from CPCB or any app you trust."
    )
    lang: Lang = Lang.EN
    activity: Activity = Activity.WALK
    duration_minutes: Annotated[int, Field(ge=15, le=240)] = 60
    profile: AdviceProfile = AdviceProfile.RUNNER


class ExplainRequest(Strict):
    city: CityKey
    hour: datetime = Field(description="Target hour (IST, naive ISO 8601).")
    current_aqi: AqiValue | None = None
    lang: Lang = Lang.EN
    lime: bool = False


class ActivityIn(Strict):
    activity: Activity
    start: HHMM
    minutes: Annotated[int, Field(ge=10, le=600)]
    movable: bool = False
    earliest: HHMM | None = None
    latest: HHMM | None = None


class PlanRequest(Strict):
    city: CityKey
    activities: Annotated[list[ActivityIn], Field(min_length=1, max_length=6)]
    current_aqi: AqiValue | None = None
    profile: Profile = Profile.ADULT
    lang: Lang = Lang.EN


class AnchorOut(BaseModel):
    tier: str  # observed | user | none
    label: str
    value: float | None = None
    observed_at: datetime | None = None
    freshness_minutes: int | None = None
    source: str
    station: str | None = None
    station_distance_km: float | None = None
    n_stations: int | None = None


class HourOut(BaseModel):
    time: datetime
    p10: float
    p50: float
    p90: float
    category: str


class WindowOut(BaseModel):
    start: datetime
    end: datetime
    mean_aqi: float
    mean_low: float
    mean_high: float


class ClearHourOut(BaseModel):
    activity: Activity
    duration_minutes: int
    best: WindowOut
    worst: WindowOut
    exposure_saving_pct: float
    band: str  # narrow | wide
    reliability_note: str


class Reliability(BaseModel):
    scenario: str
    validated: bool
    coverage_2023: float
    mean_width_2023: float
    coverage_by_band: dict[str, float]
    note: str


class ForecastResponse(BaseModel):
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
    key: str
    name: str
    points: float
    sentence: str


class ExplainResponse(BaseModel):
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
    index: int
    activity: Activity
    from_start: datetime
    to_start: datetime
    activity_pct_before: float
    activity_pct_after: float


class PlanResponse(BaseModel):
    city: str
    day_start: datetime
    budget_ug: float
    before_pct: dict[str, float]
    after_pct: dict[str, float]
    suggestions: list[SuggestionOut]
    assumptions: list[str]
    scenario: str
