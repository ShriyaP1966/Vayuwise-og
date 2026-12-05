#!/usr/bin/env python3
"""Build data/processed/city_hourly.parquet and reports/data_coverage.json.

    python scripts/prepare_data.py

Needs data/raw/cpcb-aqi.csv.gz (scripts/fetch_aqi.py) and data/raw/weather/*.csv
(scripts/fetch_weather.py).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vayuwise.config import DATA_PROCESSED  # noqa: E402
from vayuwise.data import CITY_HOURLY, build_city_hourly  # noqa: E402

REPORT = ROOT / "reports" / "data_coverage.json"


def main() -> None:
    table = build_city_hourly()
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    table.to_parquet(CITY_HOURLY, index=False)

    table["year"] = table["time"].dt.year
    coverage: dict[str, dict[str, object]] = {}
    for city, grp in table.groupby("city"):
        by_year = grp.groupby("year")["aqi"].apply(lambda s: round(float(s.notna().mean()), 3))
        coverage[str(city)] = {
            "hours_total": int(len(grp)),
            "hours_with_aqi": int(grp["aqi"].notna().sum()),
            "share_with_aqi_by_year": {str(k): v for k, v in by_year.items()},
            "mean_stations_when_observed": round(
                float(grp.loc[grp["aqi"].notna(), "n_stations"].mean()), 2
            ),
            "station_readings_clipped_at_500": int(grp["n_clipped"].sum()),
            "weather_missing_values": int(grp.drop(columns=["aqi"]).isna().sum().sum()),
        }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(coverage, indent=2))
    print(f"wrote {CITY_HOURLY.relative_to(ROOT)} ({len(table):,} rows)")
    print(f"wrote {REPORT.relative_to(ROOT)}")
    for city, info in coverage.items():
        print(f"  {city:10s} {info['share_with_aqi_by_year']}")


if __name__ == "__main__":
    main()
