"""Shwaas Budget dose and optimiser tests."""

from datetime import datetime, timedelta

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from vayuwise.aqi import aqi_to_pm25
from vayuwise.budget import (
    WHO_PM25_24H,
    Activity,
    HourlyAir,
    PlanError,
    PlannedActivity,
    Profile,
    activity_dose,
    budget_ug,
    next_best,
    optimise,
    plan_dose,
    ventilation,
)

START = datetime(2026, 12, 5, 6, 0)


def flat_air(aqi: float, hours: int = 30) -> HourlyAir:
    v = np.full(hours, aqi, dtype=float)
    return HourlyAir(START, v - 10, v, v + 10)


def conc(air: HourlyAir) -> dict[str, np.ndarray]:
    return {k: air.minute_pm25(k) for k in ("p10", "p50", "p90")}


def test_budget_reference_is_who_guideline_at_rest() -> None:
    assert budget_ug(Profile.ADULT) == pytest.approx(WHO_PM25_24H * 4.3 / 1000 * 1440)


def test_ventilation_order() -> None:
    assert ventilation(Activity.RUN) > ventilation(Activity.BRISK_WALK) > ventilation(Activity.WALK)
    assert ventilation(Activity.WALK) > ventilation(Activity.DESK)


def test_activity_dose_formula() -> None:
    air = flat_air(150)
    item = PlannedActivity(Activity.RUN, START + timedelta(hours=2), 45)
    d = activity_dose(item, air, Profile.ADULT, conc(air))
    assert d.mid == pytest.approx(aqi_to_pm25(150) * 49.0 / 1000 * 45)
    assert d.low < d.mid < d.high


def test_whole_day_at_who_level_is_100_percent() -> None:
    # AQI 25 <-> PM2.5 15 ug/m3 (Good segment: 0-30 ug/m3 maps to 0-50).
    air = flat_air(25)
    d = plan_dose([], air, Profile.ADULT, START)
    assert 100 * d.mid / budget_ug(Profile.ADULT) == pytest.approx(100)


def test_activity_outside_window_rejected() -> None:
    air = flat_air(100, hours=10)
    with pytest.raises(PlanError):
        activity_dose(
            PlannedActivity(Activity.RUN, START + timedelta(hours=9, minutes=30), 60),
            air,
            Profile.ADULT,
            conc(air),
        )


def test_optimiser_moves_run_to_clean_hour_and_respects_fixed() -> None:
    aqi = np.full(30, 300.0)
    aqi[3] = 60.0  # 09:00 is clean
    aqi[5] = 50.0  # 11:00 is cleaner but blocked by a fixed activity
    air = HourlyAir(START, aqi - 5, aqi, aqi + 5)
    run = PlannedActivity(Activity.RUN, START + timedelta(hours=12), 60, movable=True)
    desk = PlannedActivity(Activity.DESK, START + timedelta(hours=5), 60)
    new_plan, sugg = optimise([run, desk], air, Profile.ADULT)
    assert new_plan[0].start == START + timedelta(hours=3)
    assert new_plan[1] == desk
    assert len(sugg) == 1 and sugg[0].dose_after < sugg[0].dose_before
    assert (
        plan_dose(new_plan, air, Profile.ADULT, START).mid
        < plan_dose([run, desk], air, Profile.ADULT, START).mid
    )


def test_optimiser_respects_time_limits() -> None:
    aqi = np.full(30, 200.0)
    aqi[1] = 40.0  # 07:00 is clean, but the window starts at 10:00
    air = HourlyAir(START, aqi, aqi, aqi)
    run = PlannedActivity(
        Activity.RUN,
        START + timedelta(hours=12),
        60,
        movable=True,
        earliest=START + timedelta(hours=4),
        latest=START + timedelta(hours=14),
    )
    new_plan, _ = optimise([run], air, Profile.ADULT)
    assert START + timedelta(hours=4) <= new_plan[0].start <= START + timedelta(hours=14)


@given(st.floats(min_value=1, max_value=500), st.integers(min_value=10, max_value=240))
def test_dose_monotonic_in_aqi_and_duration(aqi: float, minutes: int) -> None:
    lo, hi = flat_air(aqi), flat_air(min(aqi + 50, 500))
    item = PlannedActivity(Activity.WALK, START + timedelta(hours=1), minutes)
    longer = PlannedActivity(Activity.WALK, START + timedelta(hours=1), minutes + 10)
    assert (
        activity_dose(item, lo, Profile.ADULT, conc(lo)).mid
        <= activity_dose(item, hi, Profile.ADULT, conc(hi)).mid
    )
    assert (
        activity_dose(item, lo, Profile.ADULT, conc(lo)).mid
        <= activity_dose(longer, lo, Profile.ADULT, conc(lo)).mid
    )


def test_zero_length_activity_adds_no_dose() -> None:
    air = flat_air(150)
    zero = PlannedActivity(Activity.RUN, START + timedelta(hours=2), 0)
    assert activity_dose(zero, air, Profile.ADULT, conc(air)).mid == 0
    desk_only = plan_dose([], air, Profile.ADULT, START)
    assert plan_dose([zero], air, Profile.ADULT, START).mid == pytest.approx(desk_only.mid)


def test_optimiser_never_creates_an_overlap() -> None:
    aqi = np.full(30, 250.0)
    aqi[4] = 40.0  # the clean hour is already taken by a fixed commute
    air = HourlyAir(START, aqi, aqi, aqi)
    commute = PlannedActivity(Activity.WALK, START + timedelta(hours=4), 60)
    run = PlannedActivity(Activity.RUN, START + timedelta(hours=10), 60, movable=True)
    new_plan, _ = optimise([run, commute], air, Profile.ADULT)
    moved = new_plan[0]
    assert moved.end <= commute.start or moved.start >= commute.end


def test_overlapping_fixed_activities_are_left_alone() -> None:
    air = flat_air(200)
    a = PlannedActivity(Activity.WALK, START + timedelta(hours=2), 60)
    b = PlannedActivity(Activity.DESK, START + timedelta(hours=2, minutes=30), 60)
    new_plan, sugg = optimise([a, b], air, Profile.ADULT)
    assert new_plan == [a, b] and sugg == []


def test_next_best_is_an_hour_away_and_cleanest_remaining() -> None:
    aqi = np.full(30, 300.0)
    aqi[3] = 50.0  # best hour: where the run already is
    aqi[8] = 90.0  # second best
    air = HourlyAir(START, aqi, aqi, aqi)
    run = PlannedActivity(Activity.RUN, START + timedelta(hours=3), 60, movable=True)
    alt = next_best(0, [run], air, Profile.ADULT)
    assert alt is not None
    when, dose = alt
    assert abs(when - run.start) >= timedelta(hours=1)
    assert when == START + timedelta(hours=8)
    assert dose > activity_dose(run, air, Profile.ADULT, conc(air)).mid


def test_next_best_none_when_no_room() -> None:
    air = flat_air(100, hours=2)
    run = PlannedActivity(
        Activity.RUN, START, 60, movable=True, latest=START + timedelta(minutes=30)
    )
    assert next_best(0, [run], air, Profile.ADULT) is None
