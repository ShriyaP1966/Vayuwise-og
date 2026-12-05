#!/usr/bin/env python3
"""Download the hourly CPCB AQI history (2017-2023) used as ground truth.

Run once (standard library only):

    python scripts/fetch_aqi.py

Writes data/raw/cpcb-aqi.csv.gz. Source: Vonter/india-cpcb-aqi, data derived from CPCB (ODbL).
The raw file is not redistributed with this repository.
"""

from __future__ import annotations

import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://raw.githubusercontent.com/Vonter/india-cpcb-aqi/main/data/cpcb-aqi.csv.gz"
OUT = ROOT / "data" / "raw" / "cpcb-aqi.csv.gz"
MIN_BYTES = 10_000_000  # the file is about 17.9 MB; anything far smaller is a failed download


def main() -> None:
    if OUT.exists() and OUT.stat().st_size >= MIN_BYTES:
        print(f"{OUT.relative_to(ROOT)} already present ({OUT.stat().st_size:,} bytes), skipping")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".part")
    for attempt in range(1, 6):
        try:
            with urllib.request.urlopen(URL, timeout=120) as resp, tmp.open("wb") as fh:
                shutil.copyfileobj(resp, fh)
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"  retry {attempt}/5 after error: {exc}")
            time.sleep(5 * attempt)
    else:
        sys.exit("Failed to download the AQI file. Try again in a few minutes.")
    size = tmp.stat().st_size
    if size < MIN_BYTES:
        sys.exit(f"Downloaded file is only {size:,} bytes; expected about 17.9 MB.")
    tmp.replace(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({size:,} bytes)")


if __name__ == "__main__":
    main()
