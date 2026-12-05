"""Feature tests, including the leakage test required by the model spec."""

import numpy as np
import pandas as pd
import pytest

from vayuwise.config import WEATHER_VARS
from vayuwise.features import (
    ANCHORS,
    FEATURES,
    Scenario,
    apply_scenario,
    build_history_rows,
    calendar_features,
    climatology_table,
)


def _table(days: int = 6, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    times = pd.date_range("2023-11-08", periods=24 * days, freq="h")
    df = pd.DataFrame({"city": "delhi", "time": times})
    for v in WEATHER_VARS:
        df[v] = rng.uniform(0, 100, len(times))
    df["aqi"] = rng.uniform(50, 400, len(times))
    return df


def _rows(table: pd.DataFrame) -> pd.DataFrame:
    return build_history_rows(table, climatology_table(table), (1, 6, 24, 36))


def test_no_feature_uses_aqi_after_origin() -> None:
    table = _table()
    origin = pd.Timestamp("2023-11-10 18:00")
    before = _rows(table)
    tampered = table.copy()
    after_origin = tampered["time"] > origin
    tampered.loc[after_origin, "aqi"] = 9999.0
    after = _rows(tampered)

    anchor_cols = ANCHORS
    sel_b = before[before["origin"] == origin]
    sel_a = after[after["origin"] == origin]
    pd.testing.assert_frame_equal(
        sel_b[anchor_cols].reset_index(drop=True), sel_a[anchor_cols].reset_index(drop=True)
    )
    # Targets after the origin do change, proving the tamper reached the data.
    assert (sel_a["target"] == 9999.0).all()


def test_no_feature_uses_weather_beyond_target() -> None:
    table = _table()
    origin = pd.Timestamp("2023-11-10 06:00")
    before = _rows(table)
    tampered = table.copy()
    tampered.loc[tampered["time"] > origin + pd.Timedelta(hours=6), WEATHER_VARS] = -1.0
    after = _rows(tampered)
    cols = [c for c in FEATURES if c != "climatology"]
    sel = (before["origin"] == origin) & (before["horizon"] <= 6)
    pd.testing.assert_frame_equal(
        before.loc[sel, cols].reset_index(drop=True), after.loc[sel, cols].reset_index(drop=True)
    )


def test_rows_shape_and_columns() -> None:
    rows = _rows(_table())
    assert set(FEATURES) <= set(rows.columns)
    assert set(rows["origin_hour"]) == {6, 12, 18, 20}
    assert (rows["target_time"] - rows["origin"] == pd.to_timedelta(rows["horizon"], "h")).all()


@pytest.mark.parametrize(
    ("scenario", "kept"),
    [(Scenario.FULL, ANCHORS), (Scenario.SINGLE, ["aqi_at_origin"]), (Scenario.NONE, [])],
)
def test_scenarios_mask_anchors(scenario: Scenario, kept: list[str]) -> None:
    rows = apply_scenario(_rows(_table()), scenario)
    for a in ANCHORS:
        assert rows[a].isna().all() == (a not in kept)


def test_calendar_flags() -> None:
    times = pd.DatetimeIndex(["2023-11-12 20:00", "2023-11-20 20:00", "2023-06-01 08:00"])
    delhi = calendar_features("delhi", times)
    assert delhi["diwali"].tolist() == [1, 0, 0]
    assert delhi["crop_burning"].tolist() == [1, 1, 0]
    assert calendar_features("chennai", times)["crop_burning"].tolist() == [0, 0, 0]


def test_stale_anchor_counts_as_missing() -> None:
    table = _table()
    origin = pd.Timestamp("2023-11-10 18:00")
    gap = (table["time"] > origin - pd.Timedelta(hours=4)) & (table["time"] <= origin)
    table.loc[gap, "aqi"] = np.nan
    rows = _rows(table)
    assert rows.loc[rows["origin"] == origin, "aqi_at_origin"].isna().all()
