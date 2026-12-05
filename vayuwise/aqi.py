"""CPCB National Air Quality Index (India, 2014 methodology).

Source: CPCB, "National Air Quality Index" (Oct 2014), breakpoint table and rules as
reproduced by the Government of India's Arthapedia (ies.gov.in/arthapedia).

* Sub-index for each pollutant: piecewise-linear interpolation over its breakpoints.
* Overall AQI: the maximum sub-index.
* Averaging: 24 h for PM10, PM2.5, NO2, SO2, NH3, Pb; 8 h for CO and O3.
* Sufficiency: an official AQI needs at least 3 pollutants, one of them PM2.5 or PM10, and
  each sub-index needs at least 16 hours of data. Otherwise only sub-indices are reported.

Two documented implementation choices (ours, not CPCB's):

1. Breakpoints are treated as continuous: a segment starts where the previous one ends
   (e.g. PM2.5 30-60 maps to AQI 50-100), so values like 30.5 have a well-defined index and
   the AQI <-> concentration mapping is invertible.
2. CPCB leaves "Severe" open-ended (e.g. PM2.5 "250+"). We extend it with the same width as
   the "Very Poor" segment (PM2.5 250-380, PM10 430-510, ...) and cap the index at 500.

Concentrations are in ug/m3, except CO in mg/m3.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Pollutant(StrEnum):
    """The eight pollutants in India's National Air Quality Index."""

    PM10 = "pm10"
    PM25 = "pm25"
    NO2 = "no2"
    O3 = "o3"
    CO = "co"
    SO2 = "so2"
    NH3 = "nh3"
    PB = "pb"


AQI_MAX = 500.0
MIN_POLLUTANTS = 3
MIN_HOURS = 16

# AQI index breakpoints shared by all pollutants.
INDEX_BREAKS: tuple[float, ...] = (0, 50, 100, 200, 300, 400, 500)

# Concentration breakpoints aligned with INDEX_BREAKS (last value = our Severe extension).
CONC_BREAKS: dict[Pollutant, tuple[float, ...]] = {
    Pollutant.PM10: (0, 50, 100, 250, 350, 430, 510),
    Pollutant.PM25: (0, 30, 60, 90, 120, 250, 380),
    Pollutant.NO2: (0, 40, 80, 180, 280, 400, 520),
    Pollutant.O3: (0, 50, 100, 168, 208, 748, 1288),
    Pollutant.CO: (0, 1.0, 2.0, 10, 17, 34, 51),
    Pollutant.SO2: (0, 40, 80, 380, 800, 1600, 2400),
    Pollutant.NH3: (0, 200, 400, 800, 1200, 1800, 2400),
    Pollutant.PB: (0, 0.5, 1.0, 2.0, 3.0, 3.5, 4.0),
}

UNITS: dict[Pollutant, str] = {p: ("mg/m3" if p is Pollutant.CO else "ug/m3") for p in Pollutant}

AVERAGING_HOURS: dict[Pollutant, int] = {
    p: (8 if p in (Pollutant.CO, Pollutant.O3) else 24) for p in Pollutant
}


@dataclass(frozen=True)
class Category:
    """An AQI category: key, display label and index range."""

    key: str
    label: str
    low: int
    high: int


CATEGORIES: tuple[Category, ...] = (
    Category("good", "Good", 0, 50),
    Category("satisfactory", "Satisfactory", 51, 100),
    Category("moderate", "Moderate", 101, 200),
    Category("poor", "Poor", 201, 300),
    Category("very_poor", "Very Poor", 301, 400),
    Category("severe", "Severe", 401, 500),
)


def _interp(x: float, xs: tuple[float, ...], ys: tuple[float, ...]) -> float:
    """Piecewise-linear interpolation, clamped to the last segment's end."""
    if x <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


def sub_index(pollutant: Pollutant, concentration: float) -> float:
    """Return the CPCB sub-index (0-500) for an averaged concentration in the pollutant's unit."""
    if concentration < 0 or concentration != concentration:  # negative or NaN
        raise ValueError(f"invalid concentration for {pollutant}: {concentration}")
    return _interp(concentration, CONC_BREAKS[pollutant], INDEX_BREAKS)


def concentration_for_index(pollutant: Pollutant, index: float) -> float:
    """Invert `sub_index`: the concentration that yields `index` (0-500) for a pollutant."""
    if not 0 <= index <= AQI_MAX:
        raise ValueError(f"index must be within 0-500, got {index}")
    return _interp(index, INDEX_BREAKS, CONC_BREAKS[pollutant])


def aqi_to_pm25(aqi: float) -> float:
    """PM2.5-equivalent concentration (ug/m3) for an AQI, assuming PM2.5 dominates."""
    return concentration_for_index(Pollutant.PM25, min(max(aqi, 0.0), AQI_MAX))


def category_for(aqi: float) -> Category:
    """CPCB category for an AQI value (values are rounded to the nearest integer first)."""
    value = round(min(max(aqi, 0.0), AQI_MAX))
    for cat in CATEGORIES:
        if value <= cat.high:
            return cat
    return CATEGORIES[-1]


@dataclass(frozen=True)
class Measurement:
    """An averaged concentration with the number of hourly values behind the average."""

    pollutant: Pollutant
    concentration: float
    hours: int


@dataclass(frozen=True)
class AqiResult:
    """A computed AQI, whether it meets the official rules, dominant pollutant, sub-indices."""

    value: float | None
    official: bool
    dominant: Pollutant | None
    sub_indices: dict[Pollutant, float]
    reason: str


def national_aqi(measurements: list[Measurement]) -> AqiResult:
    """Compute the National AQI, enforcing CPCB's data-sufficiency rules.

    Missing pollutants are never treated as zero; they are simply absent. Sub-indices with
    fewer than 16 hours of data are reported but not used for an official AQI. When the
    sufficiency rule fails, `value` is the maximum of the available sub-indices and
    `official` is False (a labelled approximation), or None if nothing is available.
    """
    subs = {m.pollutant: sub_index(m.pollutant, m.concentration) for m in measurements}
    sufficient = {m.pollutant for m in measurements if m.hours >= MIN_HOURS}
    if not subs:
        return AqiResult(None, False, None, {}, "no pollutant data")
    has_pm = bool(sufficient & {Pollutant.PM25, Pollutant.PM10})
    if len(sufficient) >= MIN_POLLUTANTS and has_pm:
        used = {p: subs[p] for p in sufficient}
        dominant = max(used, key=lambda p: used[p])
        return AqiResult(used[dominant], True, dominant, subs, "meets CPCB sufficiency rule")
    dominant = max(subs, key=lambda p: subs[p])
    reason = f"approximate: {len(sufficient)} pollutant(s) with >= {MIN_HOURS} h of data" + (
        "" if has_pm else ", none of them PM2.5 or PM10"
    )
    return AqiResult(subs[dominant], False, dominant, subs, reason)
