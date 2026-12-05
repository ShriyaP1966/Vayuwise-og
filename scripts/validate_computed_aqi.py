#!/usr/bin/env python3
"""Validate AQI computed from CPCB pollutant concentrations against CPCB's official hourly AQI.

    python scripts/validate_computed_aqi.py data/raw/vonter15/cpcb-air-quality-2023.parquet

Input: Vonter/india-cpcb-aqi 15-minute station data (concentrations; GitHub Releases, ODbL).
For each station: hourly means, then 24-hour means (PM2.5, PM10, NO2, SO2, NH3; at least 16 hours)
and 8-hour means for CO and O3, sub-indices with vayuwise.aqi, AQI = the maximum, only when at
least 3 pollutants including PM2.5 or PM10 are available. City value = mean over stations, as in
the official series. Two readings of CPCB's CO/O3 rule and two timestamp conventions are tried;
the report keeps all four so the choice is visible. Writes reports/computed_aqi_validation.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vayuwise.aqi import CONC_BREAKS, INDEX_BREAKS, Pollutant  # noqa: E402
from vayuwise.config import CITIES  # noqa: E402
from vayuwise.data import load_city_hourly  # noqa: E402

OUT = ROOT / "reports" / "computed_aqi_validation.json"
DAILY = {
    "PM2.5": Pollutant.PM25,
    "PM10": Pollutant.PM10,
    "NO2": Pollutant.NO2,
    "SO2": Pollutant.SO2,
    "NH3": Pollutant.NH3,
}
EIGHT = {"CO": Pollutant.CO, "Ozone": Pollutant.O3}


def column(schema_names: list[str], prefix: str) -> str:
    return next(n for n in schema_names if n.split(" (")[0] == prefix)


def load(path: Path) -> pd.DataFrame:
    pf = pq.ParquetFile(path)
    names = pf.schema_arrow.names
    cols = ["Station ID", "City", "Timestamp"] + [column(names, p) for p in [*DAILY, *EIGHT]]
    wanted = {c.name for c in CITIES.values()}
    frames = []
    for i in range(pf.metadata.num_row_groups):
        t = pf.read_row_group(i, columns=cols).to_pandas()
        frames.append(t[t["City"].isin(wanted)])
    df = pd.concat(frames, ignore_index=True)
    df.columns = ["station", "city", "ts", *DAILY, *EIGHT]
    return df


def sub_index(values: np.ndarray, pollutant: Pollutant) -> np.ndarray:
    out = np.interp(values, CONC_BREAKS[pollutant], INDEX_BREAKS)
    return np.where(np.isnan(values), np.nan, out)


def station_aqi(g: pd.DataFrame, co_o3_rule: str) -> pd.Series:
    """Hourly AQI series for one station (index = hour)."""
    hourly = g.set_index("ts")[[*DAILY, *EIGHT]].clip(lower=0).resample("h").mean()
    subs = {}
    for name, pol in DAILY.items():
        avg = hourly[name].rolling(24, min_periods=16).mean()
        subs[name] = sub_index(avg.to_numpy(), pol)
    for name, pol in EIGHT.items():
        avg8 = hourly[name].rolling(8, min_periods=6).mean()
        if co_o3_rule == "max8_in_24h":
            avg8 = avg8.rolling(24, min_periods=1).max()
        subs[name] = sub_index(avg8.to_numpy(), pol)
    s = pd.DataFrame(subs, index=hourly.index)
    n = s.notna().sum(axis=1)
    has_pm = s[["PM2.5", "PM10"]].notna().any(axis=1)
    return s.max(axis=1).where((n >= 3) & has_pm)


def main() -> None:
    raw = load(Path(sys.argv[1]))
    official = load_city_hourly()
    official = official[official["time"].dt.year == 2023].set_index(["city", "time"])["aqi"]
    keys = {c.name: c.key for c in CITIES.values()}
    report: dict[str, object] = {"source": "Vonter/india-cpcb-aqi 15-minute data, 2023 (ODbL)"}
    variants = {}
    for shift_name, shift in (("timestamps_as_IST", 0.0), ("timestamps_UTC_to_IST", 5.5)):
        df = raw.copy()
        df["ts"] = df["ts"].dt.tz_localize(None) + pd.Timedelta(hours=shift)
        for rule in ("latest_8h_mean", "max8_in_24h"):
            parts = []
            for (city, _st), g in df.groupby(["city", "station"]):
                aqi = station_aqi(g, rule)
                parts.append(
                    pd.DataFrame({"city": keys[city], "time": aqi.index, "aqi": aqi.to_numpy()})
                )
            comp = pd.concat(parts).dropna().groupby(["city", "time"])["aqi"].mean()
            both = pd.concat(
                [comp.rename("computed"), official.rename("official")], axis=1
            ).dropna()
            per_city = {}
            for city, g in both.groupby(level=0):
                per_city[city] = {
                    "hours": int(len(g)),
                    "mae": round(float((g["computed"] - g["official"]).abs().mean()), 1),
                    "bias": round(float((g["computed"] - g["official"]).mean()), 1),
                    "r": round(float(np.corrcoef(g["computed"], g["official"])[0, 1]), 3),
                }
            overall = {
                "hours": int(len(both)),
                "mae": round(float((both["computed"] - both["official"]).abs().mean()), 1),
                "r": round(float(np.corrcoef(both["computed"], both["official"])[0, 1]), 3),
            }
            variants[f"{shift_name}|{rule}"] = {"overall": overall, "by_city": per_city}
            print(shift_name, rule, overall, flush=True)
    best = min(variants, key=lambda k: variants[k]["overall"]["mae"])  # type: ignore[index]
    report["variants"] = variants
    report["best"] = best
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("best:", best, json.dumps(variants[best], indent=1))


if __name__ == "__main__":
    main()
