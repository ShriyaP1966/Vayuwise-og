#!/usr/bin/env python3
"""Small async load test for the forecast and explain endpoints.

    VAYUWISE_RATE_LIMIT=100000/minute uvicorn vayuwise.api:app --port 8765   # raise the limit
    python scripts/loadtest.py http://127.0.0.1:8765 200 10

Sends browser-style requests (weather included, as the front end does) and prints latency
percentiles per endpoint. Warm cache: the first request per city fills the 10-minute cache.
"""

from __future__ import annotations

import asyncio
import statistics
import sys
import time

import httpx

CITIES = [
    "delhi",
    "mumbai",
    "pune",
    "bengaluru",
    "hyderabad",
    "chennai",
    "kolkata",
    "lucknow",
    "ahmedabad",
]
VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation",
    "surface_pressure",
    "cloud_cover",
    "wind_speed_10m",
    "wind_direction_10m",
    "shortwave_radiation",
]


async def weather(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, object]:
    r = await client.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(VARS),
            "timezone": "Asia/Kolkata",
            "past_days": 1,
            "forecast_days": 3,
        },
    )
    h = r.json()["hourly"]
    return {"time": h["time"], **{v: h[v] for v in VARS}}


def pct(values: list[float], q: float) -> float:
    return sorted(values)[min(len(values) - 1, int(q * len(values)))]


async def main(base: str, n: int, concurrency: int) -> None:
    async with httpx.AsyncClient(timeout=60) as client:
        cities = {c["key"]: c for c in (await client.get(f"{base}/api/v1/cities")).json()}
        wx = {k: await weather(client, c["lat"], c["lon"]) for k, c in cities.items()}
        hours: dict[str, str] = {}
        for k in CITIES:  # warm the cache once per city
            r = await client.post(f"{base}/api/v1/forecast", json={"city": k, "weather": wx[k]})
            hours[k] = r.json()["hours"][6]["time"]

        sem = asyncio.Semaphore(concurrency)
        results: dict[str, list[float]] = {"forecast": [], "explain": []}
        errors = 0

        async def one(i: int) -> None:
            nonlocal errors
            city = CITIES[i % len(CITIES)]
            kind = "explain" if i % 4 == 3 else "forecast"
            body: dict[str, object] = {"city": city, "weather": wx[city]}
            if kind == "explain":
                body["hour"] = hours[city]
            async with sem:
                t = time.perf_counter()
                r = await client.post(f"{base}/api/v1/{kind}", json=body)
                results[kind].append((time.perf_counter() - t) * 1000)
                errors += r.status_code != 200

        start = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(n)))
        wall = time.perf_counter() - start

    print(
        f"{n} requests, concurrency {concurrency}, {wall:.1f} s, {n / wall:.1f} req/s, "
        f"errors {errors}"
    )
    for kind, v in results.items():
        print(
            f"{kind:9s} n={len(v):4d} p50={statistics.median(v):7.0f} ms  "
            f"p95={pct(v, 0.95):7.0f} ms  max={max(v):7.0f} ms"
        )


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1].rstrip("/"), int(sys.argv[2]), int(sys.argv[3])))
