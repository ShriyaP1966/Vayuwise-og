"""Tests for station-day -> city-hourly aggregation."""

import numpy as np
import pandas as pd

from vayuwise.data import HOUR_COLUMNS, city_hourly_aqi


def _row(city: str, station: str, date: str, values: list[float]) -> dict[str, object]:
    row: dict[str, object] = {"City": city, "Station Name": station, "Date": date}
    row.update(dict(zip(HOUR_COLUMNS, values, strict=True)))
    return row


def test_mean_across_stations_clips_and_drops_invalid() -> None:
    a = [100.0] * 24
    b = [200.0] * 24
    b[1] = 900.0  # above the CPCB scale
    b[2] = np.nan  # missing at one station only
    a[3] = 0.0  # invalid -> missing
    b[3] = np.nan
    raw = pd.DataFrame(
        [
            _row("Delhi", "S1", "2023-01-01", a),
            _row("Delhi", "S2", "2023-01-01", b),
            _row("Atlantis", "S9", "2023-01-01", a),  # unsupported city is ignored
        ]
    )
    out = city_hourly_aqi(raw).set_index("time")
    assert set(out["city"]) == {"delhi"}
    assert out.loc["2023-01-01 00:00", "aqi"] == 150
    assert out.loc["2023-01-01 01:00", "aqi"] == 300  # (100 + 500) / 2
    assert out.loc["2023-01-01 01:00", "n_clipped"] == 1
    assert out.loc["2023-01-01 02:00", "aqi"] == 100
    assert out.loc["2023-01-01 02:00", "n_stations"] == 1
    assert pd.Timestamp("2023-01-01 03:00") not in out.index
    assert len(out) == 23
