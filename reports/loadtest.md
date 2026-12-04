# Load test (recorded 5 Dec 2026)

Tool: `scripts/loadtest.py` (async httpx), browser-style requests (weather included), mixed
75% forecast / 25% explain across all 9 cities, cache warmed with one forecast per city.

**Local** (Windows laptop, 8 logical CPUs, one uvicorn worker, rate limit raised for the test,
after adding the SHAP warm-up at startup):

| Requests | Concurrency | Throughput | Errors | Forecast p50 / p95 | Explain p50 / p95 |
|---|---|---|---|---|---|
| 200 | 10 | 76 req/s | 0 | 62 / 374 ms | 63 / 805 ms |
| 400 | 20 | 108 req/s | 0 | 143 / 418 ms | 148 / 458 ms |

Plan targets: forecast p95 under 800 ms warm, explain under 3 s. Met locally.

Before the warm-up, the first explain requests built the SHAP explainer concurrently and explain
p95 was 11.1 s; building it once at startup removed that.

**Live** (Render free instance, sequential requests, not a load test): before caching CPCB-feed
failures, a city's first forecast took about 12 s because the CPCB feed times out from Render;
repeat forecasts took 0.24-0.27 s and explain about 2.5 s. See the README for the numbers after
that fix. The free instance is far smaller than the laptop, so live latency is higher.
