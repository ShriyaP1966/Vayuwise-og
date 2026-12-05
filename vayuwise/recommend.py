"""Clear Hour: the lowest-exposure window for an activity of a given length."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import numpy.typing as npt

from vayuwise.aqi import aqi_to_pm25

DEFAULT_EARLIEST_HOUR = 5  # windows may start from 05:00 ...
DEFAULT_LATEST_END_HOUR = 22  # ... and must end by 22:00


@dataclass(frozen=True)
class Window:
    """A time window with its mean forecast AQI, range and PM2.5-equivalent."""

    start: datetime
    end: datetime
    mean_aqi: float
    mean_low: float
    mean_high: float
    mean_pm25: float


@dataclass(frozen=True)
class ClearHour:
    """The cleanest and dirtiest windows and the exposure saved between them."""

    best: Window
    worst: Window
    exposure_saving_pct: float  # best vs worst window, PM2.5-equivalent


def _window(
    times: list[datetime],
    i: int,
    n: int,
    p10: npt.NDArray[np.float64],
    p50: npt.NDArray[np.float64],
    p90: npt.NDArray[np.float64],
) -> Window:
    sl = slice(i, i + n)
    return Window(
        start=times[i],
        end=times[i] + timedelta(hours=n),
        mean_aqi=round(float(p50[sl].mean()), 1),
        mean_low=round(float(p10[sl].mean()), 1),
        mean_high=round(float(p90[sl].mean()), 1),
        mean_pm25=round(float(np.mean([aqi_to_pm25(float(v)) for v in p50[sl]])), 1),
    )


def clear_hour(
    times: list[datetime],
    p10: npt.NDArray[np.float64],
    p50: npt.NDArray[np.float64],
    p90: npt.NDArray[np.float64],
    duration_minutes: int,
    earliest_hour: int = DEFAULT_EARLIEST_HOUR,
    latest_end_hour: int = DEFAULT_LATEST_END_HOUR,
) -> ClearHour | None:
    """Best and worst windows (whole hours) by mean PM2.5-equivalent of the median forecast.

    Windows must start at or after `earliest_hour` and end by `latest_end_hour` on the same day.
    Returns None if no window fits the forecast.
    """
    n = max(1, int(np.ceil(duration_minutes / 60)))
    candidates = []
    for i in range(len(times) - n + 1):
        start, end = times[i], times[i] + timedelta(hours=n)
        day = start.replace(hour=0, minute=0, second=0, microsecond=0)
        if start.hour < earliest_hour or end > day + timedelta(hours=latest_end_hour):
            continue
        candidates.append(_window(times, i, n, p10, p50, p90))
    if not candidates:
        return None
    best = min(candidates, key=lambda w: (w.mean_pm25, w.start))
    worst = max(candidates, key=lambda w: (w.mean_pm25, w.start))
    saving = 0.0 if worst.mean_pm25 == 0 else 100 * (1 - best.mean_pm25 / worst.mean_pm25)
    return ClearHour(best, worst, round(saving, 1))
