<p align="center">
  <img src="web/icons/icon.svg" alt="Vayuwise logo: a disc in the six CPCB air quality colours with a breeze line" width="96">
</p>

<h1 align="center">Vayuwise</h1>

<p align="center"><strong>Know why the air is bad. Pick your clear hour.</strong></p>

<p align="center">
  <a href="https://vayuwise.onrender.com"><img alt="Live site" src="https://img.shields.io/badge/live-vayuwise.onrender.com-3E6B4F"></a>
  <a href="https://github.com/ShriyaP1966/Vayuwise/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ShriyaP1966/Vayuwise/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-B5653A"></a>
  <img alt="Python 3.14" src="https://img.shields.io/badge/python-3.14-5E8CA6">
  <img alt="Test coverage 97%" src="https://img.shields.io/badge/coverage-97%25-3E6B4F">
  <img alt="Accessibility: axe 0 violations" src="https://img.shields.io/badge/axe-0%20violations-3E6B4F">
  <img alt="PromptWars x UDTech India 2026" src="https://img.shields.io/badge/PromptWars%20x%20UDTech-2026-D9C9A3">
</p>

**One AQI number doesn't tell you when the air will be better, how sure that is, or why; Vayuwise
does, for 9 Indian cities, hour by hour.**

**Live app: https://vayuwise.onrender.com** · Submission for **PromptWars x UDTech India 2026**
(Open Innovation) · Not medical advice.

![Vayuwise home page with a live forecast preview for Delhi](docs/screenshots/home.png)

## Problem statement and how Vayuwise answers it

PromptWars x UDTech India 2026 is an **Open Innovation** challenge with no set problem
statement, so participants choose a real-world problem. This is the one Vayuwise chose:

> Air-quality apps in India show a single AQI number. It does not tell people when the air will
> get better, how sure the forecast is, or why it expects what it does, so they cannot plan
> outdoor time, runs, school pickups or commutes around cleaner air. Vayuwise gives explainable,
> uncertainty-aware hourly AQI forecasts for 9 Indian cities and turns them into a daily
> exposure plan.

| | |
|---|---|
| **The problem** | A single AQI number does not say *when* the air improves, *how sure* a forecast is, or *why*. |
| **Who is affected** | People in Delhi, Mumbai, Pune, Bengaluru, Hyderabad, Chennai, Kolkata, Lucknow and Ahmedabad who plan time outdoors: parents on school runs, runners and walkers, commuters, outdoor workers. |
| **When the air improves** | A forecast for each of the next 36 hours, and the **Clear Hour**: the cleanest window from 5 AM to 10 PM. |
| **How sure** | An **80% range** on every hour, calibrated so it holds about 80% of the time, plus a public **Track Record** of every 2023 day. |
| **Why** | The **Why** view splits each forecast into the current reading, season, wind, humidity, sunlight and time of day (SHAP values). |
| **Plan the day** | The **Shwaas Budget** (श्वास, breath) adds up the polluted air a day's activities make you breathe and suggests better start times. **Compare** shows all 9 cities at once. |
| **For whom it works** | English, Hindi and Marathi; screen readers, keyboard, dark mode, phones; offline fallback. |
| **What is new here** | Forecasts that state their own uncertainty and reasons, planning by *exposure* (concentration x breathing rate x time) rather than by a number, and an open record of where the model fails, including two data sources it tested and rejected. |
| **Measured outcome (2023, never seen in training)** | With one current reading, typical error **23.6** AQI points vs **28.4** for repeating the reading; the 80% range held **81.2%** of the time; choosing tomorrow's slot from the forecast avoided **11.7%** of exposure vs a random hour (95% CI 11.1-12.4%). |
| **Honest limits** | City-level, not street-level; on Severe hours the range held only 60.6%; live CPCB station readings are not always available on the free host, so the best forecast needs a typed reading. See [Limitations](#limitations). |

**Why this matters.** The WHO 2021 global air quality guidelines set 15 µg/m³ as the 24-hour
PM2.5 guideline level.
People cannot change the city's air today, but they can often choose *when* to be outside. A
forecast that says when, how sure it is and why turns that choice into a plan; the Shwaas Budget
measures the plan against that same WHO guideline.

## How Vayuwise meets each evaluation criterion

| Criterion | What is in place | Evidence |
|---|---|---|
| **Problem Statement Alignment** | Every feature maps to one part of the chosen problem (when, how sure, why, plan), and the outcome is measured on a year the model never saw. | [Problem statement](#problem-statement-and-how-vayuwise-answers-it), [reports/metrics.json](reports/metrics.json), [reports/backtest.json](reports/backtest.json), [MODEL_CARD.md](MODEL_CARD.md) |
| **Code Quality** | Typed Python checked by mypy (strict), ruff (including complexity at most 10 per function) and black; front end checked by ESLint; small modules with docstrings. | [pyproject.toml](pyproject.toml), [eslint.config.mjs](eslint.config.mjs), [CI workflow](.github/workflows/ci.yml), [Project layout](#project-layout) |
| **Security** | Strict CSP and security headers, typed and bounded inputs with friendly errors, body size limit, rate limits, no CORS by default, no secrets or personal data, non-root container, `pip-audit`. | [SECURITY.md](SECURITY.md), [tests/api/test_security.py](tests/api/test_security.py), [vayuwise/api.py](vayuwise/api.py) |
| **Efficiency** | Models and the SHAP explainer load once at startup, forecasts are cached, explanations are prepared in the background, responses are gzipped, the front end is about 56 KB of plain JS with subset self-hosted fonts. | [reports/loadtest.md](reports/loadtest.md), [Quality](#quality) |
| **Testing** | 185 unit and API tests at 97% line coverage (CI fails below 95%), covering AQI boundaries, dose and optimiser edge cases, leakage, 2023 interval properties, report reproducibility, security and every API error path; 27 Playwright + axe browser tests run against the built container in CI and against the live site. | [tests/](tests), [CI workflow](.github/workflows/ci.yml), [CI runs](https://github.com/ShriyaP1966/Vayuwise/actions/workflows/ci.yml) |
| **Accessibility** | axe reports zero violations on every page in English, Hindi and Marathi and in dark mode; tests also check the skip link, visible focus, 44 px targets, reduced motion, 200% zoom and the chart data table. | [tests/e2e/test_site.py](tests/e2e/test_site.py), [docs/screenshots/mobile.png](docs/screenshots/mobile.png) |

## What you can do

- **See the next 36 hours** of AQI for your city, with an honest 80% range instead of a single guess.
- **Find your Clear Hour:** the cleanest window for a walk, run or commute (5 AM to 10 PM).
- **Ask why:** see how the current reading, season, wind, humidity, sunlight and time of day moved the forecast.
- **Plan your day with the Shwaas Budget** (श्वास, breath): add up to 6 activities for today or
  tomorrow and see how much polluted air they add up to, with better start times suggested.
- **Compare all 9 cities** and check the **Track Record**: forecast vs reality for every day of 2023.
- Use it in **English, Hindi or Marathi**, light or dark, on any screen; it also works offline.

Typing a current AQI from CPCB or any app gives the sharpest forecast. Where a forecast without a
reading was not reliable in 2023 tests (Pune and Lucknow), the site explains why and asks for one.

| Forecast | Why | Shwaas Budget |
|---|---|---|
| ![Forecast tab](docs/screenshots/forecast-desktop.png) | ![Why tab](docs/screenshots/why.png) | ![Shwaas Budget result](docs/screenshots/budget.png) |
| **Compare** | **Track Record** | **Mobile, in Hindi** |
| ![Compare tab](docs/screenshots/compare.png) | ![Track Record tab](docs/screenshots/track.png) | ![Mobile view in Hindi](docs/screenshots/mobile.png) |

## Results (2023 held-out test, real runs)

From [`reports/metrics.json`](reports/metrics.json) and [`reports/backtest.json`](reports/backtest.json);
the model never saw 2023 while training. MAE is the mean absolute error in AQI points (lower is better).

| Situation | Vayuwise MAE | Random forest | Repeat the reading | Seasonal average | 80% range held |
|---|---|---|---|---|---|
| Hourly readings | **21.9** | 24.0 | 28.4 | 37.4 | 81.3% |
| One current reading | **23.6** | 27.3 | 28.4 | 37.4 | 81.2% |
| No reading | **34.0** | 35.0 | – | 37.4 | 79.7% |

- **Honest ranges:** the 80% range held 79.5-82.3% of the time at every lead time (1-36 hours).
- **Clear Hour helps:** picking tomorrow's slot from the forecast avoided **11.7%** of exposure vs a
  random hour (95% CI 11.1-12.4%), about half of what perfect hindsight could (21.9%).

## Limitations

- **Where it struggles:** on Severe hours the range held only 60.6%; with one reading, simply
  repeating it is as good or better in Pune and Hyderabad; without a reading, Pune and Lucknow
  ranges are too narrow, so the app asks for a reading there.
- **City-level only:** the mean of a city's CPCB stations, not your street.
- **Live station readings are not always available:** CPCB's feed often times out from the free
  host (it answered on and off on 5 Dec 2026). When it does not, the app falls back to the last
  successful fetch only while its readings are under 3 hours old, shows each reading's time and
  age, and otherwise says there is no current reading and asks you to type one. The official
  data.gov.in API returned server errors when tested (5 Dec 2026).
- **Recomputing AQI from raw pollutant readings is not close enough to CPCB's official AQI** to use
  (2023: MAE 20.5, correlation 0.898; [reports/computed_aqi_validation.json](reports/computed_aqi_validation.json)),
  and a modelled CAMS estimate failed validation in all 9 cities ([reports/tier2_validation.json](reports/tier2_validation.json)).
- In 10 of the 117,051 hours in the 2023 Track Record files, the median sits up to 2 AQI points
  outside its own 80% range, where calibration narrowed a range slightly past it.
- Trained on reanalysis weather but run on forecasts; PM2.5-equivalent assumes PM2.5 dominates;
  indoor air is not modelled. Hindi and Marathi are drafts awaiting native-speaker review.
  Details: [MODEL_CARD.md](MODEL_CARD.md).

## Quick start

Needs Python 3.12+ (developed on 3.14) and Git.

```bash
git clone https://github.com/ShriyaP1966/Vayuwise.git
cd Vayuwise
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn vayuwise.api:app --port 8000     # open http://localhost:8000
```

The trained models are committed, so the app runs without downloading any data. With Docker:
`docker build -t vayuwise . && docker run -p 7860:7860 vayuwise` (open http://localhost:7860).

## Deploy

The repo includes a [`render.yaml`](render.yaml) blueprint: in Render choose **New → Blueprint**,
connect the repository and apply. It builds the `Dockerfile` and checks `/api/v1/health`;
`/api/v1/health/upstreams` reports whether the host can reach its data sources.

**Operations note:** Render's free plan sleeps after 15 idle minutes and then needs about a minute
to wake. The live site is kept awake by an external [UptimeRobot](https://uptimerobot.com) monitor
that requests `https://vayuwise.onrender.com/api/v1/health` every 5 minutes (one always-on service
fits the free plan's monthly hours).

## How it works

```mermaid
flowchart LR
  subgraph Browser
    UI["Static site: HTML, CSS, plain JS modules<br/>hand-built SVG charts, en / hi / mr"]
  end
  OM[("Open-Meteo<br/>forecast weather")]
  subgraph Server["FastAPI service (one Docker container on Render)"]
    API["/api/v1: forecast, explain, plan,<br/>compare, track-record, cities, model, health"]
    FC["forecast.py<br/>origin + reading + weather to 36 feature rows"]
    M["model.py<br/>LightGBM q10 / q50 / q90<br/>+ conformal offsets"]
    X["explain.py<br/>SHAP, optional LIME"]
    B["budget.py / recommend.py<br/>Shwaas Budget, Clear Hour"]
    L["live.py<br/>CPCB feed, Open-Meteo fallback, cache"]
  end
  R[("models/ + reports/<br/>committed")]
  UI -- "city weather (coordinates only)" --> OM
  UI -- "JSON + weather" --> API
  API --> FC --> M
  API --> X
  API --> B
  API --> L
  M --- R
```

LightGBM quantile models forecast each of the next 36 hours from the current reading (if any),
weather, season, time of day and festival and crop-burning flags. They were trained on CPCB hourly
AQI for 2018-2021, their 80% ranges calibrated on 2022 (separately for hourly readings, one
reading and no reading), and tested on 2023. The browser fetches each city's weather from
Open-Meteo itself because the free host's shared IP is rate-limited there; the server validates
every value. Explanations are SHAP values on the median model, prepared in the background when a
forecast is served.

**Reproduce the model** (data is downloaded, not committed):

```bash
python scripts/fetch_aqi.py          # CPCB hourly AQI history (about 18 MB)
python scripts/fetch_weather.py      # ERA5 weather for 9 cities (resumable)
python scripts/prepare_data.py       # city-hourly table and coverage report
python -m vayuwise.train             # about 8 minutes on a laptop CPU
python -m vayuwise.backtest          # Track Record data and decision backtest
```

`scripts/validate_tier2.py` and `scripts/validate_computed_aqi.py` reproduce the two data-source
validations above.

## Project layout

```
vayuwise/      Python package: the API (api.py), forecasting (features, model, forecast,
               calibrate), explanations (explain), Shwaas Budget and Clear Hour (budget,
               recommend), CPCB AQI maths (aqi), live data (live), translations (i18n),
               training and backtests (train, backtest)
web/           Static front end: index.html, css/, js/ (ES modules), locales/ (en, hi, mr),
               fonts/, icons/, service worker
models/        Trained LightGBM models, conformal offsets, climatology (committed)
reports/       2023 test metrics, backtests, data validations, load test (committed)
scripts/       Data download and preparation, validations, link check, load test,
               translation review export
tests/         unit/ (maths, features, budget, reports), api/ (contracts, security),
               e2e/ (Playwright + axe against a running server)
docs/          README screenshots and the translation review sheet
```

## Tech stack

| Layer | Tools |
|---|---|
| Model | LightGBM quantile regression, conformalised quantile regression, scikit-learn (random-forest baseline), SHAP, LIME |
| Data | pandas, NumPy, PyArrow; CPCB AQI via Vonter/india-cpcb-aqi; Open-Meteo (ERA5 history, live forecasts) |
| API | FastAPI, Pydantic, Uvicorn, httpx, slowapi (rate limiting) |
| Front end | Semantic HTML, CSS, plain ES modules (about 56 KB, no framework), self-hosted fonts, service worker |
| Quality | pytest, Hypothesis, Playwright, axe-core, ruff, black, mypy (strict), pip-audit, Lighthouse |
| Delivery | Docker (non-root), GitHub Actions CI, Render (free web service) |

## Quality

- **Tests:** 185 unit and API tests at 97% coverage: AQI maths and category boundaries, dose and
  optimiser edge cases, leakage, conformal interval properties on the committed 2023 results,
  reproducibility of the headline numbers, locale parity, API contracts with upstreams mocked,
  and security (headers, CORS, rate and size limits, hostile inputs, safe errors). Plus 27
  Playwright + axe browser tests: every page with zero accessibility violations in English, Hindi
  and Marathi and in dark mode, all 9 cities, read-aloud stop, mobile layout, 200% zoom, skip
  link, focus and target sizes, reduced motion, the chart data table and the offline fallback.
  They run in CI against the built container and pass against the live site.
  `scripts/check_links.py` checks every route and link.
- **Lighthouse (mobile, Forecast tab, run by CI on every push):** accessibility 100, best
  practices 100, SEO 100. Performance varies with GitHub's shared runners: 72, 76, 84 and 98 on
  5 Dec 2026 for the same front-end code. First paint is 0.8 s with no layout shift; on slow
  runs, about 0.7 s of script work under Lighthouse's 4x CPU slowdown adds blocking time.
- **Latency on the free host:** see [reports/loadtest.md](reports/loadtest.md).
- **Security:** strict Content Security Policy, HSTS and other headers, validated and bounded
  inputs, rate limiting, fixed upstream hosts only, no accounts or tracking, non-root container,
  `pip-audit` in CI.

Run the checks: `python -m pytest --ignore=tests/e2e --cov=vayuwise`,
`ruff check vayuwise tests scripts`, `mypy`, `npx eslint web` (after
`npm install --no-save eslint@9 @eslint/js@9 globals@15`); browser tests: start the server, then
`VAYUWISE_URL=http://127.0.0.1:8000 python -m pytest tests/e2e`.

**Translations:** a reviewer can correct [docs/translation-review.csv](docs/translation-review.csv)
and apply it with `python scripts/i18n_review.py apply`.

## Data sources and attribution

- Contains data derived from CPCB via [Vonter/india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi), licensed [ODbL](https://opendatacommons.org/licenses/odbl/1.0/). The raw files are not redistributed.
- Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
- Breathing rates: US EPA Exposure Factors Handbook (2011), Table 6-2. Clean-air reference: WHO global air quality guidelines (2021), 15 µg/m³ 24-hour PM2.5.
- Fonts: Fraunces, Inter, Noto Sans Devanagari (SIL Open Font License), self-hosted.

## Roadmap (not built)

Neighbourhood forecasts with low-cost sensors, pollutant-level models, a live forecast-vs-reality
scoreboard, school and workplace dashboards, WhatsApp alerts and a B2B API.

## License

Code is released under the [MIT License](LICENSE) © 2026 Shriya Patil. Data keeps its own
licences: CPCB-derived data (ODbL) and Open-Meteo weather (CC BY 4.0).
