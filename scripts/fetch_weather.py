#!/usr/bin/env python3
"""Download hourly historical weather for Vayuwise's cities from Open-Meteo.

Run this ONCE on a computer with internet access (standard library only, no installs):

    python scripts/fetch_weather.py

It writes data/raw/weather/<city>.csv for every city in vayuwise/config.py.
Weather data: Open-Meteo.com (CC BY 4.0), derived from ERA5 reanalysis. Free for non-commercial use.
"""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vayuwise.config import CITIES, WEATHER_VARS  # noqa: E402

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
START_YEAR, END_YEAR = 2018, 2023
OUT_DIR = ROOT / "data" / "raw" / "weather"


def fetch_year(lat: float, lon: float, year: int, retries: int = 5) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": f"{year}-01-01",
        "end_date": f"{year}-12-31",
        "hourly": ",".join(WEATHER_VARS),
        "timezone": "Asia/Kolkata",
    }
    url = f"{ARCHIVE_URL}?{urllib.parse.urlencode(params)}"
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                return json.load(resp)["hourly"]
        except (urllib.error.URLError, TimeoutError, KeyError) as exc:
            wait = 5 * attempt
            print(f"  retry {attempt}/{retries} after error: {exc} (waiting {wait}s)")
            time.sleep(wait)
    raise SystemExit(f"Failed to download {year} for ({lat}, {lon}). Try again in a few minutes.")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for city in CITIES.values():
        out = OUT_DIR / f"{city.key}.csv"
        if out.exists():
            print(f"{city.name}: already downloaded, skipping")
            continue
        print(f"{city.name}: downloading {START_YEAR}-{END_YEAR}")
        rows = []
        for year in range(START_YEAR, END_YEAR + 1):
            hourly = fetch_year(city.lat, city.lon, year)
            for i, ts in enumerate(hourly["time"]):
                rows.append([ts] + [hourly[v][i] for v in WEATHER_VARS])
            time.sleep(1.5)  # be polite to the free API
        with out.open("w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["time", *WEATHER_VARS])
            writer.writerows(rows)
        print(f"  wrote {out.relative_to(ROOT)} ({len(rows)} rows)")
    print("Done.")


if __name__ == "__main__":
    main()
