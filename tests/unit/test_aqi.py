"""Tests for the CPCB National AQI implementation."""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from vayuwise.aqi import (
    AQI_MAX,
    CONC_BREAKS,
    INDEX_BREAKS,
    Measurement,
    Pollutant,
    aqi_to_pm25,
    category_for,
    concentration_for_index,
    national_aqi,
    sub_index,
)

P = Pollutant

# Upper ends of each category from the CPCB 2014 breakpoint table (Good .. Very Poor).
CPCB_TABLE = {
    P.PM10: (50, 100, 250, 350, 430),
    P.PM25: (30, 60, 90, 120, 250),
    P.NO2: (40, 80, 180, 280, 400),
    P.O3: (50, 100, 168, 208, 748),
    P.CO: (1.0, 2.0, 10, 17, 34),
    P.SO2: (40, 80, 380, 800, 1600),
    P.NH3: (200, 400, 800, 1200, 1800),
    P.PB: (0.5, 1.0, 2.0, 3.0, 3.5),
}


@pytest.mark.parametrize("pollutant", list(P))
def test_breakpoints_match_cpcb_table(pollutant: Pollutant) -> None:
    assert CONC_BREAKS[pollutant][1:6] == CPCB_TABLE[pollutant]
    for conc, index in zip(CPCB_TABLE[pollutant], (50, 100, 200, 300, 400), strict=True):
        assert sub_index(pollutant, conc) == pytest.approx(index)


def test_worked_examples() -> None:
    # PM2.5 of 75 ug/m3 lies halfway through Moderate (60-90 -> 100-200).
    assert sub_index(P.PM25, 75) == pytest.approx(150)
    # PM10 of 300 ug/m3 lies halfway through Poor (250-350 -> 200-300).
    assert sub_index(P.PM10, 300) == pytest.approx(250)
    # CO of 6 mg/m3 lies halfway through Moderate (2-10 -> 100-200).
    assert sub_index(P.CO, 6) == pytest.approx(150)


def test_severe_is_capped_at_500() -> None:
    assert sub_index(P.PM25, 10_000) == AQI_MAX
    assert sub_index(P.PM25, 380) == AQI_MAX


@pytest.mark.parametrize("bad", [-1.0, math.nan])
def test_invalid_concentration_rejected(bad: float) -> None:
    with pytest.raises(ValueError):
        sub_index(P.PM25, bad)


def test_index_out_of_range_rejected() -> None:
    with pytest.raises(ValueError):
        concentration_for_index(P.PM25, 501)


@pytest.mark.parametrize(
    ("aqi", "key"),
    [
        (0, "good"),
        (50, "good"),
        (51, "satisfactory"),
        (100, "satisfactory"),
        (101, "moderate"),
        (200, "moderate"),
        (200.4, "moderate"),
        (201, "poor"),
        (250, "poor"),
        (300, "poor"),
        (301, "very_poor"),
        (400, "very_poor"),
        (401, "severe"),
        (500, "severe"),
        (999, "severe"),
    ],
)
def test_categories(aqi: float, key: str) -> None:
    assert category_for(aqi).key == key


def test_official_aqi_is_max_sub_index() -> None:
    result = national_aqi(
        [Measurement(P.PM25, 75, 24), Measurement(P.PM10, 120, 24), Measurement(P.NO2, 30, 20)]
    )
    assert result.official
    assert result.dominant is P.PM25
    assert result.value == pytest.approx(150)


def test_needs_pm_for_official_aqi() -> None:
    result = national_aqi(
        [Measurement(P.NO2, 30, 24), Measurement(P.SO2, 20, 24), Measurement(P.CO, 1.5, 8 + 8)]
    )
    assert not result.official
    assert "PM2.5 or PM10" in result.reason
    assert result.value is not None


def test_needs_three_pollutants_and_16_hours() -> None:
    two = national_aqi([Measurement(P.PM25, 75, 24), Measurement(P.PM10, 120, 24)])
    assert not two.official
    short = national_aqi(
        [Measurement(P.PM25, 75, 24), Measurement(P.PM10, 120, 24), Measurement(P.NO2, 30, 10)]
    )
    assert not short.official


def test_missing_pollutants_are_not_zero() -> None:
    result = national_aqi([Measurement(P.PM25, 200, 24)])
    assert result.sub_indices == {P.PM25: pytest.approx(sub_index(P.PM25, 200))}
    assert result.value == pytest.approx(sub_index(P.PM25, 200))


def test_no_data() -> None:
    result = national_aqi([])
    assert result.value is None and not result.official


@given(st.floats(min_value=0, max_value=AQI_MAX, allow_nan=False))
def test_aqi_pm25_round_trip(aqi: float) -> None:
    assert sub_index(P.PM25, aqi_to_pm25(aqi)) == pytest.approx(aqi, abs=1e-9)


@given(st.sampled_from(list(P)), st.floats(min_value=0, max_value=1, allow_nan=False))
def test_concentration_round_trip(pollutant: Pollutant, frac: float) -> None:
    conc = frac * CONC_BREAKS[pollutant][-1]
    assert concentration_for_index(pollutant, sub_index(pollutant, conc)) == pytest.approx(
        conc, rel=1e-9, abs=1e-9
    )


@given(
    st.floats(min_value=0, max_value=2000, allow_nan=False),
    st.floats(min_value=0, max_value=2000, allow_nan=False),
)
def test_sub_index_monotonic(a: float, b: float) -> None:
    lo, hi = sorted((a, b))
    assert sub_index(P.PM10, lo) <= sub_index(P.PM10, hi)


def test_index_breaks_shape() -> None:
    assert all(len(v) == len(INDEX_BREAKS) for v in CONC_BREAKS.values())
