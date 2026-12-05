"""Shwaas Budget: how much polluted air a day's plan makes you breathe, and when to move things.

Dose (ug) = PM2.5-equivalent concentration (ug/m3) x ventilation (L/min) / 1000 x minutes.

* Concentration: forecast AQI converted to PM2.5-equivalent by inverting the CPCB PM2.5
  breakpoints, i.e. assuming PM2.5 is the dominant pollutant (see `aqi.aqi_to_pm25`).
* Ventilation: US EPA Exposure Factors Handbook (2011), Table 6-2, mean short-term inhalation
  rates, males and females combined.
* Budget: a full day at rest (sedentary rate) breathing air at the WHO 2021 24-hour PM2.5
  guideline of 15 ug/m3. Results are reported as % of that reference.
* Indoor air is not modelled: every minute uses the outdoor city forecast. This is a
  simplification for comparing plans, not a measure of personal exposure or health risk.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

import numpy as np
import numpy.typing as npt

from vayuwise.aqi import aqi_to_pm25

WHO_PM25_24H = 15.0  # ug/m3, WHO global air quality guidelines 2021
DAY_MINUTES = 24 * 60
SEARCH_STEP_MINUTES = 30


class Profile(StrEnum):
    """Who is breathing: sets the breathing-rate table and the daily budget."""

    ADULT = "adult"
    CHILD = "child"
    ELDER = "elder"


class Intensity(StrEnum):
    """Activity intensity levels from the EPA Exposure Factors Handbook, Table 6-2."""

    SLEEP = "sleep"
    SEDENTARY = "sedentary"
    LIGHT = "light"
    MODERATE = "moderate"
    HIGH = "high"


# L/min means from EPA EFH 2011 Table 6-2.
# Adult: 31 to <41 y; child: 6 to <11 y; elder: 61 to <71 y.
VENTILATION: dict[Profile, dict[Intensity, float]] = {
    Profile.ADULT: {
        Intensity.SLEEP: 4.6,
        Intensity.SEDENTARY: 4.3,
        Intensity.LIGHT: 12.0,
        Intensity.MODERATE: 27.0,
        Intensity.HIGH: 49.0,
    },
    Profile.CHILD: {
        Intensity.SLEEP: 4.5,
        Intensity.SEDENTARY: 4.8,
        Intensity.LIGHT: 11.0,
        Intensity.MODERATE: 22.0,
        Intensity.HIGH: 42.0,
    },
    Profile.ELDER: {
        Intensity.SLEEP: 5.2,
        Intensity.SEDENTARY: 4.9,
        Intensity.LIGHT: 12.0,
        Intensity.MODERATE: 26.0,
        Intensity.HIGH: 47.0,
    },
}


class Activity(StrEnum):
    """Activities a user can plan, each mapped to an intensity."""

    SLEEP = "sleep"
    DESK = "desk"
    WALK = "walk"
    BRISK_WALK = "brisk_walk"
    JOG = "jog"
    RUN = "run"
    CYCLING = "cycling"
    COMMUTE = "commute"


ACTIVITY_INTENSITY: dict[Activity, Intensity] = {
    Activity.SLEEP: Intensity.SLEEP,
    Activity.DESK: Intensity.SEDENTARY,
    Activity.WALK: Intensity.LIGHT,
    Activity.BRISK_WALK: Intensity.MODERATE,
    Activity.JOG: Intensity.HIGH,
    Activity.RUN: Intensity.HIGH,
    Activity.CYCLING: Intensity.MODERATE,
    Activity.COMMUTE: Intensity.LIGHT,
}


def ventilation(activity: Activity, profile: Profile = Profile.ADULT) -> float:
    """Breathing rate in m3/min for an activity and profile."""
    return VENTILATION[profile][ACTIVITY_INTENSITY[activity]]


def budget_ug(profile: Profile = Profile.ADULT) -> float:
    """Reference dose: a day at rest breathing air at the WHO 24-hour PM2.5 guideline."""
    return WHO_PM25_24H * VENTILATION[profile][Intensity.SEDENTARY] / 1000 * DAY_MINUTES


@dataclass(frozen=True)
class PlannedActivity:
    """An activity at a start time and duration, optionally movable within limits."""

    activity: Activity
    start: datetime
    minutes: int
    movable: bool = False
    earliest: datetime | None = None
    latest: datetime | None = None  # latest allowed start

    @property
    def end(self) -> datetime:
        """When the activity (or forecast window) ends."""
        return self.start + timedelta(minutes=self.minutes)


@dataclass(frozen=True)
class HourlyAir:
    """Forecast AQI quantiles for consecutive hours starting at `start` (naive IST)."""

    start: datetime
    p10: npt.NDArray[np.float64]
    p50: npt.NDArray[np.float64]
    p90: npt.NDArray[np.float64]

    @property
    def end(self) -> datetime:
        """When the activity (or forecast window) ends."""
        return self.start + timedelta(hours=len(self.p50))

    def minute_pm25(self, which: str) -> npt.NDArray[np.float64]:
        """PM2.5-equivalent concentration for every minute of the window."""
        aqi = getattr(self, which)
        conc = np.array([aqi_to_pm25(float(v)) for v in aqi])
        return np.repeat(conc, 60)


@dataclass(frozen=True)
class Dose:
    """Inhaled PM2.5 in micrograms at the low, middle and high forecast."""

    low: float
    mid: float
    high: float


class PlanError(ValueError):
    """The plan cannot be evaluated against the available forecast."""


def _minute_index(air: HourlyAir, when: datetime) -> int:
    return int((when - air.start).total_seconds() // 60)


def activity_dose(
    item: PlannedActivity,
    air: HourlyAir,
    profile: Profile,
    conc: dict[str, npt.NDArray[np.float64]],
) -> Dose:
    """PM2.5 inhaled during one activity: concentration x breathing rate x minutes."""
    a, b = _minute_index(air, item.start), _minute_index(air, item.end)
    if a < 0 or b > len(conc["p50"]):
        raise PlanError("activity falls outside the forecast window")
    rate = ventilation(item.activity, profile) / 1000
    return Dose(*(float(conc[k][a:b].sum() * rate) for k in ("p10", "p50", "p90")))


def _concentrations(air: HourlyAir) -> dict[str, npt.NDArray[np.float64]]:
    return {k: air.minute_pm25(k) for k in ("p10", "p50", "p90")}


def plan_dose(
    plan: list[PlannedActivity],
    air: HourlyAir,
    profile: Profile,
    day_start: datetime,
    minutes: int = DAY_MINUTES,
) -> Dose:
    """Dose over a window: listed activities plus the rest of the window at rest (sedentary)."""
    conc = _concentrations(air)
    rest = PlannedActivity(Activity.DESK, day_start, minutes)
    total = np.array(list(_as_tuple(activity_dose(rest, air, profile, conc))))
    rest_rate = ventilation(Activity.DESK, profile) / 1000
    for item in plan:
        d = _as_tuple(activity_dose(item, air, profile, conc))
        a, b = _minute_index(air, item.start), _minute_index(air, item.end)
        rest_part = [float(conc[k][a:b].sum() * rest_rate) for k in ("p10", "p50", "p90")]
        total += np.array(d) - np.array(rest_part)
    return Dose(*(float(v) for v in total))


def _as_tuple(d: Dose) -> tuple[float, float, float]:
    return (d.low, d.mid, d.high)


def _overlaps(item: PlannedActivity, others: list[PlannedActivity]) -> bool:
    return any(item.start < o.end and o.start < item.end for o in others)


@dataclass(frozen=True)
class Suggestion:
    """A proposed move of one activity and the dose before and after."""

    index: int
    activity: Activity
    original_start: datetime
    suggested_start: datetime
    dose_before: float
    dose_after: float


def optimise(
    plan: list[PlannedActivity], air: HourlyAir, profile: Profile
) -> tuple[list[PlannedActivity], list[Suggestion]]:
    """For each movable activity, the start (30-min steps, no overlaps) with the lowest dose."""
    conc = _concentrations(air)
    current = list(plan)
    suggestions = []
    for i, item in enumerate(plan):
        if not item.movable:
            continue
        others = [p for j, p in enumerate(current) if j != i]
        lo = max(item.earliest or air.start, air.start)
        hi = min(item.latest or air.end, air.end - timedelta(minutes=item.minutes))
        best, best_dose = item, activity_dose(item, air, profile, conc).mid
        start = lo
        while start <= hi:
            cand = replace(item, start=start)
            if not _overlaps(cand, others):
                d = activity_dose(cand, air, profile, conc).mid
                if d < best_dose - 1e-9:
                    best, best_dose = cand, d
            start += timedelta(minutes=SEARCH_STEP_MINUTES)
        current[i] = best
        if best.start != item.start:
            suggestions.append(
                Suggestion(
                    i,
                    item.activity,
                    item.start,
                    best.start,
                    activity_dose(item, air, profile, conc).mid,
                    best_dose,
                )
            )
    return current, suggestions


NEXT_BEST_GAP = timedelta(hours=1)


def next_best(
    index: int, plan: list[PlannedActivity], air: HourlyAir, profile: Profile
) -> tuple[datetime, float] | None:
    """Best start for a movable activity at least an hour away from its current start.

    Used to show an honest alternative when the plan is already at its lowest-dose time.
    """
    item = plan[index]
    conc = _concentrations(air)
    others = [p for j, p in enumerate(plan) if j != index]
    lo = max(item.earliest or air.start, air.start)
    hi = min(item.latest or air.end, air.end - timedelta(minutes=item.minutes))
    best: tuple[datetime, float] | None = None
    start = lo
    while start <= hi:
        cand = replace(item, start=start)
        if abs(start - item.start) >= NEXT_BEST_GAP and not _overlaps(cand, others):
            d = activity_dose(cand, air, profile, conc).mid
            if best is None or d < best[1] - 1e-9:
                best = (start, d)
        start += timedelta(minutes=SEARCH_STEP_MINUTES)
    return best
