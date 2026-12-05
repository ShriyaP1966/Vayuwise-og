# Vayuwise

**Know why the air is bad. Pick your clear hour.**

> People in Indian cities plan walks, runs, school drop-offs and commutes around a single AQI number. That number doesn't say when the air will be better, how sure the forecast is, or why. Vayuwise forecasts hourly air quality with calibrated uncertainty, explains the model's drivers in plain language, shows its own track record, and plans your day to minimise how much polluted air you actually breathe.

**Live app: https://vayuwise.onrender.com** (free hosting: the first visit after 15 idle minutes takes about a minute to wake up).

[![CI](https://github.com/ShriyaP1966/Vayuwise/actions/workflows/ci.yml/badge.svg)](https://github.com/ShriyaP1966/Vayuwise/actions/workflows/ci.yml)

Not medical advice. Forecasts are model output, not CPCB measurements.

![Vayuwise forecast for Delhi: 36-hour median with 80% band, Clear Hour marked](docs/screenshots/forecast-desktop.png)

## What it answers

| Question | Feature | How |
|---|---|---|
| What might the air be like over the coming hours? | **Next 36 hours** | Hourly CPCB-scale AQI forecast for 9 cities: median and calibrated 80% prediction interval |
| How reliable is it? | **Reliability note** and **Track Record** | Every forecast says how often its band held in the 2023 backtest for the same situation and city; a full forecast-vs-reality page for 2023 |
| Why does the model expect that? | **Why panel** | SHAP contributions of 7 input groups, in AQI points, per hour and across all hours; optional LIME as a second method |
| When is outdoor air better for *me*? | **Clear Hour** | Lowest-exposure window for your activity and duration (5 AM-10 PM) |
| How much will my day make me breathe? | **Shwaas Budget** (signature feature) | Turns up to 6 activities into a PM2.5-equivalent dose, compares it with a clean-air day, and suggests better start times |
| What should I do? | **Advice by profile** | Runner, commuter, child, older adult, asthma: rule-based from CPCB's category health statements |

The site has tabs for **Home, Forecast, Why, Shwaas Budget, Compare** (all 9 cities from one
request), **Track Record, Health Guide** and **About**, plus FAQ, Help and Contact, Privacy and Terms.
Also: English, Hindi and Marathi; read-aloud you can pause and stop; light and dark themes;
offline fallback to the last saved forecast; CSV download; `.ics` calendar export and a share card
(both generated in the browser). The city, language, theme and a typed reading carry across tabs;
the reading lives only in memory and the URL and is never stored.

**Translations are drafts.** The Hindi and Marathi text was written for this project and has not yet
been reviewed by native speakers.

| Home | Why | Shwaas Budget |
|---|---|---|
| ![Home with live preview](docs/screenshots/home.png) | ![Why panel](docs/screenshots/why.png) | ![Shwaas Budget result](docs/screenshots/budget.png) |
| **Compare** | **Track Record** | **Mobile (Hindi)** |
| ![Compare cities](docs/screenshots/compare.png) | ![Track record](docs/screenshots/track.png) | ![Mobile view in Hindi](docs/screenshots/mobile.png) |

## Results (2023 held-out test, real runs)

All numbers come from `reports/metrics.json` and `reports/backtest.json`, produced by
`make train` and `make backtest`. The 2023 test year was used only for this reporting. MAE is the
mean absolute error in AQI points; "persistence" repeats the reading at the forecast origin;
"seasonal average" is the 2018-2021 city-month-hour mean.

| Situation | Vayuwise MAE | RMSE | R² | Random forest | Persistence | Seasonal average | 80% band coverage | Mean band width |
|---|---|---|---|---|---|---|---|---|
| Hourly readings (full) | **21.9** | 33.6 | 0.79 | 24.0 | 28.4 | 37.4 | 81.3% | 74 |
| One current reading | **23.6** | 35.7 | 0.76 | 27.3 | 28.4 | 37.4 | 81.2% | 80 |
| No reading | **34.0** | 49.9 | 0.53 | 35.0 | – | 37.4 | 79.7% | 107 |

By hours ahead (one current reading):

| Hours ahead | MAE | Persistence | Coverage | Band width |
|---|---|---|---|---|
| 1-6 | 18.9 | 21.6 | 82.3% | 68 |
| 7-12 | 23.8 | 29.8 | 81.0% | 80 |
| 13-24 | 23.9 | 27.4 | 81.0% | 81 |
| 25-36 | 25.6 | 32.1 | 81.0% | 86 |

By city:

| City | MAE (one reading) | Persistence | Seasonal avg | Coverage | MAE (no reading) | Coverage (no reading) |
|---|---|---|---|---|---|---|
| Delhi | 36.7 | 55.4 | 52.7 | 80.1% | 42.9 | 85.7% |
| Mumbai | 19.6 | 21.8 | 31.1 | 81.6% | 30.7 | 75.5% |
| Pune | 29.0 | 28.8 | 36.7 | 72.8% | 38.5 | 59.7% |
| Bengaluru | 13.1 | 17.2 | 17.8 | 76.5% | 15.8 | 85.7% |
| Hyderabad | 14.4 | 13.5 | 20.7 | 82.9% | 21.4 | 82.9% |
| Chennai | 16.3 | 22.5 | 21.8 | 87.2% | 19.1 | 92.0% |
| Kolkata | 22.9 | 29.6 | 42.6 | 81.9% | 35.2 | 82.7% |
| Lucknow | 37.8 | 38.0 | 71.8 | 77.7% | 69.3 | 64.3% |
| Ahmedabad | 23.2 | 28.7 | 41.0 | 89.6% | 33.0 | 87.6% |

By observed CPCB category (one reading):

| Category | Hours | MAE | Seasonal avg | Coverage |
|---|---|---|---|---|
| Good | 40,588 | 12.1 | 30.9 | 67.9% |
| Satisfactory | 219,690 | 14.7 | 27.5 | 85.4% |
| Moderate | 154,669 | 31.1 | 44.5 | 80.0% |
| Poor | 36,319 | 47.3 | 61.0 | 79.0% |
| Very Poor | 12,607 | 45.9 | 57.8 | 79.0% |
| Severe | 4,036 | 54.3 | 90.4 | 60.6% |

### Where it struggles (reported, not hidden)

- **Persistence is as good or better with a single reading in Pune (28.8 vs 29.0) and Hyderabad
  (13.5 vs 14.4).** Lucknow is level (38.0 vs 37.8). Our first model, which predicted AQI
  directly, lost to persistence in Pune, Hyderabad and Lucknow; switching to predicting the change
  from the current reading fixed Lucknow and narrowed the others
  (`reports/metrics_direct_target.json` keeps the earlier numbers).
- **Severe hours:** the 80% band held only 60.6% of the time. Extreme episodes are rare in training.
- **Without a reading, Pune (59.7%) and Lucknow (64.3%) bands are too narrow**, and in Pune and
  Hyderabad the model is no better than the seasonal average. The app therefore refuses to show a
  no-reading forecast where 2023 coverage was under 70%, and asks for a reading instead.
- **Without a reading, "Poor" hours** have higher error than the seasonal average (64.6 vs 61.0).

### Does the Clear Hour help? (decision backtest)

Every 2023 day, a forecast issued at 18:00 (with that hour's reading) picks tomorrow's 1-hour
slot between 05:00 and 21:00; each option is scored on the **actual** AQI, converted to
PM2.5-equivalent. 3,152 city-days; 95% confidence intervals from 1,000 bootstrap resamples of days.

| Compared with | Exposure avoided by Vayuwise | 95% CI | Avoidable with perfect hindsight | Share of that gain captured |
|---|---|---|---|---|
| A random hour | 11.7% | 11.1-12.4% | 21.9% | 54% |
| A fixed 7 AM habit | 12.0% | 10.9-13.2% | 22.1% | 54% |
| A fixed 6 PM habit | 5.8% | 5.0-6.4% | 16.6% | 35% |

By city vs a random hour: Delhi 19.0%, Chennai 15.8%, Kolkata 13.4%, Bengaluru 11.6%,
Lucknow 10.3%, Ahmedabad 10.1%, Mumbai 8.0%, Pune 6.8%, Hyderabad 5.5%. Against a 6 PM habit,
Pune shows no gain (-0.6%, CI -2.6 to 1.4%).

### Serving check: late readings

When serving, the freshest reading can arrive up to ~10 h after the latest forecast origin
(origins are 06, 12, 18 and 20 IST). Re-scoring 2023 with the anchor taken 2-10 h late, the 80%
band still held 79.8-80.8% of the time, with MAE 25.1-26.2 (vs 23.6 when on time).

## How it works

```
 Browser (plain ES modules, hand-built SVG)
   │  fetches the city's hourly weather from Open-Meteo directly (no location shared)
   ▼
 FastAPI (one container) ── /api/v1/forecast, /explain, /plan, /track-record, /cities, /model, /health
   │  ├─ live.py     CPCB station feed (Tier 1, when reachable) + Open-Meteo fallback, 30-min cache
   │  ├─ forecast.py latest origin (06/12/18/20 IST) + anchor + weather → 36 feature rows
   │  ├─ model.py    3 LightGBM quantile models (q10/q50/q90) on the residual from a baseline
   │  │              + conformal offsets per anchor scenario × horizon band
   │  ├─ explain.py  SHAP TreeExplainer (7 driver groups), optional LIME
   │  ├─ recommend.py Clear Hour   ├─ budget.py Shwaas Budget + optimiser
   │  └─ i18n.py     fixed en/hi/mr templates (no free-text generation)
   ▼
 models/ (committed, 9 MB)   reports/ (metrics, backtest, track-record series)
```

**Data.** CPCB official hourly AQI 2017-2023 (Vonter/india-cpcb-aqi), averaged across each city's
stations; ERA5 hourly weather from Open-Meteo. Splits are chronological: train 2018-2021,
calibrate 2022, test 2023. Coverage per city-year is in `reports/data_coverage.json`.

**Model.** One direct multi-horizon model (horizon 1-36 h is a feature) with AQI anchors
(level at origin, 6 h and 24 h means, 24 h change), city-month-hour climatology from training years,
weather at the target hour (wind, humidity, dew-point depression, 3 h pressure tendency, 6 h rain,
radiation, cloud, temperature), calendar, a Diwali window and a north-India crop-burning flag.
Anchors are masked together in 35% of training rows so the model also works with one reading or
none. Intervals use conformalised quantile regression calibrated on 2022, separately for each
anchor scenario and horizon band. A leakage test fails if any feature uses AQI after the origin.
Training takes about 8 minutes on a laptop CPU. Details: [MODEL_CARD.md](MODEL_CARD.md).

**Shwaas Budget** (श्वास, *śvāsa*: breath). Dose = PM2.5-equivalent concentration × breathing rate × minutes.
- AQI → PM2.5-equivalent by inverting CPCB's PM2.5 breakpoints, **assuming PM2.5 is the dominant
  pollutant** (results are labelled "PM2.5-equivalent").
- Breathing rates: US EPA Exposure Factors Handbook (2011), Table 6-2 means (adult 31-<41 y:
  sleep 4.6, sedentary 4.3, light 12, moderate 27, high 49 L/min; child and older-adult rows too).
- Budget = a day at rest breathing air at the WHO 2021 24-hour PM2.5 guideline (15 µg/m³).
- Indoor air is not modelled. It is a planning aid, not a measure of personal exposure.

**CPCB AQI module.** `vayuwise/aqi.py` implements the National AQI (CPCB, 2014): sub-indices by
piecewise-linear interpolation, overall AQI = maximum, the 3-pollutant / PM-required / 16-hour
sufficiency rule. It returns labelled approximations, never treats a missing pollutant as zero,
and has Hypothesis round-trip tests.

## Current-AQI sources (the source of every value is shown)

| Tier | Status on the live site |
|---|---|
| 1. CPCB station feed (`airquality.cpcb.gov.in` RSS) | Works key-less and covers all 9 cities from India, but **times out from the hosting provider** (Render, Singapore). The deployed app falls back automatically; with a host in India it shows the mean of fresh stations, the nearest station, its distance, the observation time and "observed station reading, not your doorstep". |
| 2. Modelled estimate (Open-Meteo Air Quality / CAMS) | **Validated and disabled in every city.** `scripts/validate_tier2.py` builds an approximate AQI from CAMS pollutants, fits a per-city correction on Aug-Dec 2022 and tests on 2023 ([reports/tier2_validation.json](reports/tier2_validation.json)). Correlation with CPCB was 0.25-0.71; only Mumbai (0.65) and Kolkata (0.71) reached 0.6, and neither passed the other checks: Mumbai's corrected estimate was worse than the seasonal average (MAE 34.3 vs 31.2), and forecasts started from Kolkata's kept only 63% band coverage. |
| 3. Your reading, or none | Enter an AQI from CPCB or any app you trust (not stored). With no reading, the forecast uses weather, season and time only, and only where that situation was validated (≥ 70% coverage in 2023). A typical value is never shown as if it were the current AQI. |

**Live forecast-vs-reality logging (Phase B) is not built**; the Track Record page says so. It
needs Tier 1 observations to reconcile against, and the CPCB feed is unreachable from the host, so
logged forecasts could not be scored yet. The intended schema: `city, created_at, target_time, p10, p50, p90, anchor_tier, anchor_source,
model_version`, reconciled later against Tier 1 observations, in an external database.

## Engineering

- **Security:** Pydantic validation with enums and bounds (including browser-sent weather), rate
  limiting (slowapi), CSP / HSTS / nosniff / Referrer-Policy / Permissions-Policy, same-origin
  only, fixed upstream hosts (no user-supplied URLs), timeouts and retries, safe error messages,
  no accounts, no tracking (FastAPI's built-in telemetry is switched off), non-root Docker,
  `pip-audit` in CI.
- **Testing:** 125 unit and API tests (AQI maths, dose, optimiser, features, leakage, conformal
  coverage, i18n wording, locale parity and placeholders, API contracts with upstreams mocked),
  Hypothesis property tests, 92% coverage (training script excluded), and 20 Playwright + axe
  end-to-end tests: every tab and footer page with zero axe violations in English, Hindi and
  Marathi (and dark theme), a scan for leftover English in Hindi and Marathi pages, read-aloud
  stop, routing, mobile menu, no horizontal scroll at 360 px, all 9 cities and the offline fallback.
  They pass against the built container in CI and against the live URL. `scripts/check_links.py`
  checks every internal route and external link.
- **Accessibility:** landmarks, one `h1`, skip link, labelled controls, visible focus, keyboard
  use, `aria-live` results, text summary and data table for every chart, category = colour + text +
  shape, `prefers-reduced-motion`, 44 px targets, language switching sets `lang`.
- **Performance:** about 56 KB of JS (17 KB gzipped), no framework, self-hosted fonts, gzip, cached
  upstream calls, models and SHAP explainer loaded once, no layout shift (pages render before data
  arrives into reserved space). Lighthouse 13.7 (mobile): live Home page 97 performance, 100
  accessibility, 100 best practices, 100 SEO; the Forecast tab measured 93 / 100 / 100 / 100 against
  the same build locally (Lighthouse could not record a trace for the live hash URL, error
  NO_NAVSTART). Live latency: first forecast for a city 0.4-0.5 s, cached 0.2-0.3 s, explain about
  2.5 s; locally p95 under 420 ms (forecast) and 810 ms (explain) at 10-20 concurrent requests
  ([reports/loadtest.md](reports/loadtest.md)).

## Run it

```bash
python -m venv .venv && .venv/Scripts/activate      # or source .venv/bin/activate
pip install -r requirements.txt
make data       # downloads CPCB AQI history and ERA5 weather, builds data/processed (not committed)
make train      # ~8 min on a laptop CPU; writes models/ and reports/metrics.json
make backtest   # writes reports/backtest.json and track-record series
make serve      # http://localhost:8000
make test       # unit + API tests with coverage
```

Models are committed, so `make serve` works without the data steps.

**Deploy (Render, free):** the repo has a `render.yaml` Blueprint. In Render choose
**New → Blueprint**, connect this repository and apply; it builds the `Dockerfile` and checks
`/api/v1/health`. `GET /api/v1/health/upstreams` reports whether the host can reach Open-Meteo and
the CPCB feed. `scripts/deploy_hf.sh` deploys to a Hugging Face Docker Space instead (needs a
PRO account for Docker Spaces).

## Data and attribution

- Contains data derived from CPCB via [Vonter/india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi) (ODbL). The raw file is not redistributed.
- Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0), free for non-commercial use; a commercial launch needs a paid plan or self-hosting.
- Live readings: CPCB station feed, [airquality.cpcb.gov.in](https://airquality.cpcb.gov.in/).
- Fonts: Fraunces, Inter, Noto Sans Devanagari (SIL Open Font License), self-hosted.
- Code: MIT ([LICENSE](LICENSE)).

## Limitations

City-level only (mean of a city's stations, not your street); station mix changes over the years;
training uses reanalysis weather but serving uses forecasts; PM2.5-equivalent assumes PM2.5
dominates; Diwali dates for 2019 and 2020 could not be confirmed from a primary source; no
indoor-air model; the 2023 backtest is historical, not live evidence. See [MODEL_CARD.md](MODEL_CARD.md).

## Startup roadmap (not built)

Station- and neighbourhood-level forecasts with low-cost sensors; pollutant-level models; a live
forecast-vs-reality scoreboard; school and workplace dashboards; WhatsApp alerts; a paid
weather/air-quality data plan; a B2B API for fitness and schooling apps.

More: [docs/design-notes.md](docs/design-notes.md) · [docs/DEMO.md](docs/DEMO.md)
