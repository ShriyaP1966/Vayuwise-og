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

**Live** (Render free instance, sequential requests from India, not a load test):

| Request | Before caching CPCB failures | After |
|---|---|---|
| First forecast for a city | ~12 s (two CPCB connection timeouts) | 0.42-0.54 s |
| Repeat forecast (cached) | 0.24-0.27 s | 0.23-0.29 s |
| Explain (SHAP, 36 hours) | ~2.5 s | 2.42-2.51 s |

The free instance has a small CPU share, so explain is slower than locally but within the 3 s
target. The live site was not load-tested, to stay within the host's fair use.

**Lighthouse** (13.7.0, mobile preset) on https://vayuwise.onrender.com: performance 94,
accessibility 100, best practices 100, SEO 100 (FCP 1.1 s, LCP 2.4 s, TBT 190 ms, CLS 0.049).
The desktop preset failed to record a trace (Lighthouse error NO_NAVSTART) on two attempts; its
accessibility, best-practices and SEO scores were 100.

**Lighthouse after the v2 redesign (5 Dec 2026, 13.7.0, mobile):** live Home page 97 / 100 / 100 / 100
(FCP 1.0 s, LCP 2.2 s, TBT 120 ms, CLS 0). Forecast tab 93 / 100 / 100 / 100 (FCP 0.8 s, LCP 2.9 s,
TBT 160 ms, CLS 0.016) on the same build served locally; on the live hash URL Lighthouse failed to
record a trace (NO_NAVSTART) in five attempts, so no live Forecast-tab performance score is claimed.

**Final live check (5 Dec 2026, evening, sequential requests with browser-supplied weather):**
forecast n=27 p50 0.29 s, p95 0.60 s, max 1.13 s; explain n=9 p50 3.00 s, p95 3.36 s.
Lighthouse 13.7.0 mobile on https://vayuwise.onrender.com/#/forecast?city=delhi: 97 / 100 / 100 / 100.

**After background explanations (5 Dec 2026, about 20:15 IST, live, 9 cities, sequential):** the
forecast endpoint now starts the 36-hour SHAP computation in the background, so the Why tab reads a
ready result. Forecast p50 0.52 s, p95 0.57 s. Explain when opened about 3 s after the forecast (the
normal flow): p50 0.29 s, p95 0.44 s. Explain requested immediately after a fresh forecast (worst
case): p50 2.90 s, p95 3.21 s, still bound by the free plan's CPU. Explanation values are unchanged.
