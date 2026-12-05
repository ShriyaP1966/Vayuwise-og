#!/usr/bin/env python3
"""Validate Tier 2 (modelled current AQI from Open-Meteo CAMS) against CPCB, per city.

    python scripts/validate_tier2.py

1. Approximate AQI from CAMS PM2.5, PM10, NO2, SO2 (24 h means) and CO, O3 (8 h means) with
   vayuwise.aqi (no NH3 or Pb in CAMS, so this is never an official AQI).
2. Per-city linear bias correction fitted on 2022 (CAMS archive starts 4 Aug 2022).
3. On 2023: correlation and MAE vs CPCB city AQI, and forecasts started from the corrected
   estimate (scored like the 'single reading' scenario).

A city is enabled only if 2023 correlation >= 0.6, the corrected estimate beats the seasonal
average, and forecasts from it keep >= 70% band coverage and beat the no-reading forecast.
Writes reports/tier2_validation.json, read by the API.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vayuwise.aqi import Pollutant, sub_index  # noqa: E402
from vayuwise.config import CALIB_END, CITIES, HORIZONS  # noqa: E402
from vayuwise.data import load_city_hourly  # noqa: E402
from vayuwise.features import Scenario, apply_scenario, build_history_rows  # noqa: E402
from vayuwise.metrics import interval_metrics, point_metrics  # noqa: E402
from vayuwise.model import ForecastModel  # noqa: E402

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
CAMS_VARS = {
    "pm2_5": (Pollutant.PM25, 24, 1.0),
    "pm10": (Pollutant.PM10, 24, 1.0),
    "nitrogen_dioxide": (Pollutant.NO2, 24, 1.0),
    "sulphur_dioxide": (Pollutant.SO2, 24, 1.0),
    "carbon_monoxide": (Pollutant.CO, 8, 0.001),  # ug/m3 -> mg/m3
    "ozone": (Pollutant.O3, 8, 1.0),
}
MIN_R, MIN_COVERAGE = 0.6, 0.7
OUT = ROOT / "reports" / "tier2_validation.json"
CAMS_DIR = ROOT / "data" / "raw" / "cams"  # local cache, not committed


def fetch(lat: float, lon: float) -> pd.DataFrame:
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(CAMS_VARS),
        "start_date": "2022-08-01",
        "end_date": "2023-12-31",
        "timezone": "Asia/Kolkata",
    }
    cache = CAMS_DIR / f"{lat:.4f}_{lon:.4f}.csv"
    if cache.exists():
        return pd.read_csv(cache, index_col="time", parse_dates=["time"])
    for attempt in range(1, 6):
        try:
            resp = httpx.get(URL, params=params, timeout=120).raise_for_status()
            break
        except httpx.HTTPError as exc:
            print(f"  retry {attempt}/5: {type(exc).__name__}")
            time.sleep(5 * attempt)
    else:
        raise SystemExit("CAMS download failed; try again later")
    hourly = resp.json()["hourly"]
    df = pd.DataFrame({k: hourly[k] for k in CAMS_VARS}, dtype=float)
    df.index = pd.DatetimeIndex(pd.to_datetime(hourly["time"]), name="time")
    CAMS_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(cache)
    return df


def approx_aqi(cams: pd.DataFrame) -> pd.Series:
    """Max of available sub-indices from rolling means (16 of 24 h, 6 of 8 h required)."""
    subs = []
    for var, (pollutant, hours, scale) in CAMS_VARS.items():
        mean = (
            (cams[var].clip(lower=0) * scale)
            .rolling(hours, min_periods=16 if hours == 24 else 6)
            .mean()
            .clip(lower=0)
        )
        subs.append(mean.map(lambda c, p=pollutant: np.nan if pd.isna(c) else sub_index(p, c)))
    return pd.concat(subs, axis=1).max(axis=1, skipna=True).rename("cams_aqi")


def main() -> None:
    model = ForecastModel.load()
    table = load_city_hourly()
    rows = build_history_rows(table, model.climatology, HORIZONS)
    test = rows[rows["origin"] > pd.Timestamp(CALIB_END)].dropna(subset=["target"])
    report: dict[str, object] = {"criteria": {"min_r_2023": MIN_R, "min_coverage": MIN_COVERAGE}}
    cities: dict[str, object] = {}
    for key, city in CITIES.items():
        cams = approx_aqi(fetch(city.lat, city.lon))
        time.sleep(1)
        obs = table[table["city"] == key].set_index("time")["aqi"]
        joined = pd.concat([cams, obs.rename("cpcb")], axis=1, sort=True).dropna()
        fit = joined[joined.index <= pd.Timestamp(CALIB_END)]
        ev = joined[joined.index > pd.Timestamp(CALIB_END)]
        slope, intercept = np.polyfit(fit["cams_aqi"], fit["cpcb"], 1)
        corrected = (intercept + slope * ev["cams_aqi"]).clip(1, 500)
        r = float(np.corrcoef(ev["cams_aqi"], ev["cpcb"])[0, 1])
        clim = test[test["city"] == key].drop_duplicates("target_time").set_index("target_time")
        clim_mae = float(
            (clim["climatology"] - clim["target"]).abs().reindex(ev.index).dropna().mean()
        )

        # Forecasts started from the corrected CAMS estimate at each 2023 origin.
        est = (intercept + slope * cams).clip(1, 500)
        sub = test[test["city"] == key].copy()
        sub["aqi_at_origin"] = est.reindex(sub["origin"]).to_numpy()
        sub = apply_scenario(sub.dropna(subset=["aqi_at_origin"]), Scenario.SINGLE)
        pred = model.predict(sub, Scenario.SINGLE)
        y = sub["target"].to_numpy()
        fc = {
            **point_metrics(y, pred["p50"].to_numpy()),
            **interval_metrics(y, pred["p10"].to_numpy(), pred["p90"].to_numpy()),
        }
        none = apply_scenario(sub, Scenario.NONE)
        none_mae = point_metrics(y, model.predict(none, Scenario.NONE)["p50"].to_numpy())["mae"]

        estimate_mae = float((corrected - ev["cpcb"]).abs().mean())
        enabled = bool(
            r >= MIN_R
            and estimate_mae < clim_mae
            and fc["coverage"] >= MIN_COVERAGE
            and fc["mae"] < none_mae
        )
        cities[key] = {
            "fit_hours_2022": int(len(fit)),
            "eval_hours_2023": int(len(ev)),
            "slope": round(float(slope), 4),
            "intercept": round(float(intercept), 2),
            "r_2023": round(r, 3),
            "raw_mae_2023": round(float((ev["cams_aqi"] - ev["cpcb"]).abs().mean()), 1),
            "corrected_mae_2023": round(estimate_mae, 1),
            "seasonal_average_mae_2023": round(clim_mae, 1),
            "forecast_from_estimate_2023": fc,
            "forecast_no_reading_mae_2023": none_mae,
            "enabled": enabled,
        }
        print(key, json.dumps(cities[key]))
    report["cities"] = cities
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
