"""Clear Hour and conformal calibration tests."""

from datetime import datetime, timedelta

import numpy as np
import pytest

from vayuwise.calibrate import (
    apply_interval,
    band_of,
    bands_of,
    conformal_offset,
    sorted_quantiles,
)
from vayuwise.recommend import clear_hour

START = datetime(2026, 12, 5, 0, 0)
TIMES = [START + timedelta(hours=i) for i in range(36)]


def test_clear_hour_finds_lowest_window_within_waking_hours() -> None:
    p50 = np.full(36, 200.0)
    p50[3] = 20.0  # 03:00 is clean but before 05:00
    p50[8] = 80.0
    p50[9] = 90.0
    res = clear_hour(TIMES, p50 - 10, p50, p50 + 10, 90)
    assert res is not None
    assert res.best.start == START + timedelta(hours=8)
    assert res.best.end == START + timedelta(hours=10)
    assert res.exposure_saving_pct > 0
    assert res.worst.mean_aqi == 200.0


def test_clear_hour_none_when_nothing_fits() -> None:
    times = [START + timedelta(hours=i) for i in range(4)]  # 00:00-03:00 only
    p = np.full(4, 100.0)
    assert clear_hour(times, p, p, p, 60) is None


def test_window_must_end_by_latest_hour() -> None:
    p50 = np.full(36, 200.0)
    p50[21] = 10.0  # 21:00-22:00 is allowed for 60 min, not for 120 min
    assert clear_hour(TIMES, p50, p50, p50, 60).best.start.hour == 21  # type: ignore[union-attr]
    assert clear_hour(TIMES, p50, p50, p50, 120).best.start.hour != 21  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("h", "band"), [(1, "1-6"), (6, "1-6"), (7, "7-12"), (24, "13-24"), (36, "25-36")]
)
def test_bands(h: int, band: str) -> None:
    assert band_of(h) == band
    assert bands_of([h])[0] == band


def test_band_out_of_range() -> None:
    with pytest.raises(ValueError):
        band_of(37)


def test_conformal_offset_achieves_coverage() -> None:
    rng = np.random.default_rng(0)
    y = rng.normal(0, 10, 5000)
    lo, hi = np.full_like(y, -5.0), np.full_like(y, 5.0)  # too narrow on purpose
    q = conformal_offset(lo, hi, y, 0.8)
    assert q > 0
    y_new = rng.normal(0, 10, 5000)
    covered = np.mean((y_new >= lo - q) & (y_new <= hi + q))
    assert covered == pytest.approx(0.8, abs=0.03)


def test_conformal_offset_needs_rows() -> None:
    with pytest.raises(ValueError):
        conformal_offset(np.array([]), np.array([]), np.array([]), 0.8)


def test_sorted_quantiles_and_clipping() -> None:
    a, b, c = sorted_quantiles(np.array([5.0]), np.array([3.0]), np.array([4.0]))
    assert (a[0], b[0], c[0]) == (3.0, 4.0, 5.0)
    lo, hi = apply_interval(np.array([10.0]), np.array([490.0]), 20.0)
    assert lo[0] == 0.0 and hi[0] == 500.0
