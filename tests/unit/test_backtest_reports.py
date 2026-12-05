"""Backtest pipeline and the committed 2023 reports.

The pipeline functions run on a small synthetic table with the committed model, so their logic
is checked without the raw data. The report tests check properties of the real 2023 numbers
that ship with the repo, and that the headline figures quoted in the docs match them.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vayuwise import backtest
from vayuwise.config import HORIZONS, ROOT, WEATHER_VARS
from vayuwise.features import build_history_rows
from vayuwise.metrics import interval_metrics
from vayuwise.model import ForecastModel

REPORTS = ROOT / "reports"
CITY_FILES = sorted((REPORTS / "backtest").glob("*.json"))


@pytest.fixture(scope="module")
def model() -> ForecastModel:
    return ForecastModel.load()


@pytest.fixture(scope="module")
def synthetic(model: ForecastModel) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(7)
    frames = []
    for city in ("delhi", "mumbai"):
        times = pd.date_range("2023-11-01", periods=24 * 6, freq="h")
        df = pd.DataFrame({"city": city, "time": times})
        for v in WEATHER_VARS:
            df[v] = rng.uniform(0, 100, len(times))
        df["aqi"] = (
            150
            + 100 * np.sin(np.arange(len(times)) / 24 * 2 * np.pi)
            + rng.normal(0, 10, len(times))
        )
        frames.append(df)
    table = pd.concat(frames, ignore_index=True)
    rows = build_history_rows(table, model.climatology, HORIZONS)
    return table, rows.dropna(subset=["target"])


def test_decision_backtest_is_bounded_and_reproducible(
    model: ForecastModel,
    synthetic: tuple[pd.DataFrame, pd.DataFrame],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(backtest, "BOOTSTRAP", 50)
    _, test = synthetic
    a = backtest.decision_backtest(test, model, np.random.default_rng(1))
    b = backtest.decision_backtest(test, model, np.random.default_rng(1))
    assert a == b  # same seed, same result
    assert set(a["by_city"]) == {"delhi", "mumbai"}
    overall = a["overall"]
    assert overall["days"] == sum(c["days"] for c in a["by_city"].values()) > 0
    for ref in ("vs_random", "vs_habit_07", "vs_habit_18"):
        r = overall[ref]
        # Hindsight (the oracle) can never do worse than the forecast's pick.
        assert r["oracle_avoided_pct"] >= r["exposure_avoided_pct"]
        lo, hi = r["ci95"]
        assert lo <= hi


def test_anchor_lag_check_covers_every_lag(
    model: ForecastModel, synthetic: tuple[pd.DataFrame, pd.DataFrame]
) -> None:
    table, test = synthetic
    out = backtest.anchor_lag_check(table, test, model)
    assert [o["lag_hours"] for o in out] == list(backtest.ANCHOR_LAGS)
    counts = [o["n"] for o in out]
    assert counts == sorted(counts, reverse=True)  # longer lags leave fewer scorable hours
    assert all(o["mae"] >= 0 and 0 <= o["coverage"] <= 1 for o in out)


def test_track_series_writes_one_ordered_file_per_city(
    model: ForecastModel,
    synthetic: tuple[pd.DataFrame, pd.DataFrame],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(backtest, "SERIES_DIR", tmp_path)
    backtest.track_series(synthetic[1], model)
    files = sorted(p.stem for p in tmp_path.glob("*.json"))
    assert files == ["delhi", "mumbai"]
    data = json.loads((tmp_path / "delhi.json").read_text())
    assert data["columns"] == ["time", "p10", "p50", "p90", "observed"]
    for rows in data["days"].values():
        for _, p10, p50, p90, _obs in rows:
            assert p10 <= p50 <= p90


# --- The committed 2023 results ----------------------------------------------------------


def _track_rows() -> np.ndarray:
    rows = []
    for f in CITY_FILES:
        for day in json.loads(f.read_text(encoding="utf-8"))["days"].values():
            rows.extend(r[1:] for r in day)
    return np.array(rows, dtype=float)


def test_track_record_covers_all_cities_for_2023() -> None:
    assert len(CITY_FILES) == 9
    for f in CITY_FILES:
        days = json.loads(f.read_text(encoding="utf-8"))["days"]
        assert min(days) >= "2023-01-01" and max(days) <= "2023-12-31"
        assert len(days) > 200, f.stem


def test_2023_intervals_are_ordered_and_hold_near_80_percent() -> None:
    r = _track_rows()
    p10, p50, p90, obs = r.T
    assert np.all(p10 <= p90)
    # Conformal offsets can narrow an interval slightly past the median: known, rare and tiny.
    crossed = (p10 > p50) | (p50 > p90)
    assert crossed.mean() < 1e-4
    assert max((p10 - p50).max(), (p50 - p90).max()) <= 2
    cov = interval_metrics(obs, p10, p90)["coverage"]
    # Conformal calibration on 2022 targets 80%; 2023 should land close to it.
    assert 0.75 <= cov <= 0.87, cov


def test_conformal_coverage_by_lead_time_in_reports() -> None:
    m = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    assert m["nominal_coverage"] == 0.8
    for scenario in ("full", "single", "none"):
        bands = m["scenarios"][scenario]["by_horizon_band"]
        assert set(bands) == {"1-6", "7-12", "13-24", "25-36"}
        for band, v in bands.items():
            # Calibrated intervals stay within a few points of nominal at every lead time.
            cov = v["interval"]["coverage"]
            assert 0.75 <= cov <= 0.85, (scenario, band, cov)
            # The learned model beats the seasonal-average baseline in every band.
            assert v["model"]["mae"] < v["climatology"]["mae"], (scenario, band)


def test_insights_regenerate_exactly_from_metrics() -> None:
    m = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    b = json.loads((REPORTS / "backtest.json").read_text(encoding="utf-8"))
    assert backtest.insights(m) == b["insights"]
    for s, v in m["scenarios"].items():
        assert b["scenarios"][s]["overall"] == v["overall"]


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def test_headline_numbers_in_docs_match_reports() -> None:
    m = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    d = json.loads((REPORTS / "backtest.json").read_text(encoding="utf-8"))["decision"]["overall"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    single = m["scenarios"]["single"]["overall"]
    quoted = [
        f"{m['scenarios']['full']['overall']['model']['mae']:.1f}",
        f"{single['model']['mae']:.1f}",
        f"{single['persistence']['mae']:.1f}",
        f"{m['scenarios']['none']['overall']['model']['mae']:.1f}",
        _pct(single["interval"]["coverage"]),
        f"{d['vs_random']['exposure_avoided_pct']}%",
        f"{d['vs_random']['oracle_avoided_pct']}%",
    ]
    lo, hi = d["vs_random"]["ci95"]
    quoted.append(f"{lo}-{hi}%")
    for q in quoted:
        assert q in readme, q
