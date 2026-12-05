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
  <img alt="Test coverage 91%" src="https://img.shields.io/badge/coverage-91%25-3E6B4F">
  <img alt="Accessibility: axe 0 violations" src="https://img.shields.io/badge/axe-0%20violations-3E6B4F">
  <img alt="PromptWars x UDTech India 2026" src="https://img.shields.io/badge/PromptWars%20x%20UDTech-2026-D9C9A3">
</p>

> **Submission for PromptWars x UDTech India 2026, Open Innovation track.**
> Live app: **https://vayuwise.onrender.com** (free hosting: the first visit after 15 idle minutes
> takes about a minute to wake up). Not medical advice.

![Vayuwise home page with a live forecast preview](docs/screenshots/home.png)

## Why we built it

> People in Indian cities plan walks, runs, school drop-offs and commutes around a single AQI number. That number doesn't say when the air will be better, how sure the forecast is, or why. Vayuwise forecasts hourly air quality with calibrated uncertainty, explains the model's drivers in plain language, shows its own track record, and plans your day to minimise how much polluted air you actually breathe.

Air quality apps tell you what the air is like *now*. Families, runners and commuters need to know
**when** it will be better, **how far to trust** that, and **what to change** in their day. Vayuwise
is built around those questions, and it is honest about its own accuracy: every forecast says how
often similar forecasts were right on data the model never saw.

## What it does

| Question | Feature | How |
|---|---|---|
| What will the air be like over the next 36 hours? | **Forecast** | Hourly CPCB-scale AQI for 9 cities: a median and a calibrated 80% prediction interval |
| When is the air best for my walk or run? | **Clear Hour** | The lowest-exposure window for your activity and duration, 5 AM to 10 PM |
| Why does the model expect that? | **Why** | SHAP contributions of 7 input groups (current reading, season, wind, humidity, sunlight, time of day, festival and crop-burning season), in AQI points, hour by hour; optional LIME as a second view |
| How much polluted air will my day add up to? | **Shwaas Budget** (श्वास, breath) | Turns up to 6 activities into a PM2.5-equivalent dose, compares it with a clean-air day, and suggests better start times for today or tomorrow |
| Which city is cleanest right now? | **Compare** | All 9 cities side by side, from one request |
| Can I trust it? | **Track Record** | Forecast vs reality for every 2023 day, honesty of the 80% range, error by hours ahead, and where it struggles |
| What should I do? | **Health Guide** | Advice for runners, commuters, children, older adults and people with asthma, based on CPCB's category health statements |

Where a forecast without a current reading was not reliable in 2023 tests (Pune and Lucknow), the
site does not guess: it explains why and asks for a reading instead.

Also: English, Hindi and Marathi (drafts awaiting native-speaker review; a reviewer can correct
[docs/translation-review.csv](docs/translation-review.csv) and apply it with
`python scripts/i18n_review.py apply`); read-aloud with pause
and stop; light and dark themes; works offline with the last forecast; CSV download; calendar
(`.ics`) export and a share card. No accounts, no tracking, and a reading you type is never stored.

| Forecast | Why | Shwaas Budget |
|---|---|---|
| ![Forecast tab](docs/screenshots/forecast-desktop.png) | ![Why tab](docs/screenshots/why.png) | ![Shwaas Budget result](docs/screenshots/budget.png) |
| **Compare** | **Track Record** | **Mobile, in Hindi** |
| ![Compare tab](docs/screenshots/compare.png) | ![Track Record tab](docs/screenshots/track.png) | ![Mobile view in Hindi](docs/screenshots/mobile.png) |

## Using the site

1. Pick your **City** (and **Language**, **Theme**) in the header.
2. Open **Forecast**. If you have a current AQI from CPCB or any app, type it in for a sharper
   forecast. The chip at the top says where the starting value came from.
3. Choose your activity in **Clear Hour**, then see **Why** the model expects that.
4. In **Shwaas Budget**, pick today or tomorrow, adjust the sample plan and press **Calculate**.

## Results (2023 held-out test, real runs)

All numbers come from [`reports/metrics.json`](reports/metrics.json) and
[`reports/backtest.json`](reports/backtest.json). The model never saw 2023 while training.
MAE is the mean absolute error in AQI points (lower is better).

| Situation | Vayuwise MAE | Random forest | Repeat the reading | Seasonal average | 80% range held |
|---|---|---|---|---|---|
| Hourly readings | **21.9** | 24.0 | 28.4 | 37.4 | 81.3% |
| One current reading | **23.6** | 27.3 | 28.4 | 37.4 | 81.2% |
| No reading | **34.0** | 35.0 | – | 37.4 | 79.7% |

- **Honest ranges:** the 80% range held 79.5-82.3% of the time at every lead time (1-36 hours).
- **Clear Hour works:** picking tomorrow's slot from the forecast avoided **11.7%** of exposure
  vs a random hour (95% CI 11.1-12.4%), about half of what perfect hindsight could (21.9%).
- **Where it struggles (reported, not hidden):** on Severe hours the range held only 60.6%; with
  one reading, simply repeating it is as good or better in Pune and Hyderabad; without a reading,
  Pune and Lucknow ranges are too narrow, so the app asks for a reading there instead.

Per city, per hour-ahead and per category tables: the **Track Record** tab and
[MODEL_CARD.md](MODEL_CARD.md).

## Architecture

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

**Offline pipeline:** CPCB hourly AQI 2017-2023 (Vonter/india-cpcb-aqi) and ERA5 weather →
`prepare_data.py` → `train.py` (train 2018-2021, calibrate 2022, test 2023) → `backtest.py` →
`models/` and `reports/`. The browser fetches each city's weather from Open-Meteo itself, because
the free host's shared IP is rate-limited there; the server validates every value.

## Tech stack

| Layer | Tools |
|---|---|
| Model | LightGBM quantile regression, conformalised quantile regression, scikit-learn (random-forest baseline), SHAP, LIME |
| Data | pandas, NumPy, PyArrow; CPCB AQI via Vonter/india-cpcb-aqi; Open-Meteo (ERA5 history, live forecasts) |
| API | FastAPI, Pydantic, Uvicorn, httpx, slowapi (rate limiting) |
| Front end | Semantic HTML, CSS, plain ES modules (about 56 KB, no framework), self-hosted fonts, service worker |
| Quality | pytest, Hypothesis, Playwright, axe-core, ruff, black, mypy (strict), pip-audit, Lighthouse |
| Delivery | Docker (non-root), GitHub Actions CI, Render (free web service) |

## Quality checks

- **Tests:** 125 unit and API tests (AQI maths, dose, optimiser, leakage, calibration, locale
  parity, API contracts with upstreams mocked) at 91% coverage, plus 21 Playwright + axe browser
  tests: every page with zero accessibility violations in English, Hindi and Marathi, read-aloud
  stop, mobile layout and the offline fallback. They run in CI against the built container and
  pass against the live site.
- **Lighthouse (mobile):** live Forecast tab 97 performance, 100 accessibility, 100 best
  practices, 100 SEO. CI also reports Lighthouse scores for the Forecast tab on every push.
- **Live latency (5 Dec 2026, free host):** forecast p95 0.60 s (27 requests, all 9 cities);
  explanations p95 3.36 s, a little over our 3 s target on the free plan's small CPU. Details in
  [reports/loadtest.md](reports/loadtest.md).
- **Security:** strict Content Security Policy, HSTS and other headers, validated and bounded
  inputs, rate limiting, fixed upstream hosts only, no accounts or tracking, non-root container,
  `pip-audit` in CI.

## Run it yourself

Needs Python 3.12+ (developed on 3.14) and Git.

```bash
git clone https://github.com/ShriyaP1966/Vayuwise.git
cd Vayuwise
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn vayuwise.api:app --port 8000     # open http://localhost:8000
```

The trained models are committed, so the app runs without downloading any data. To rebuild
everything from scratch:

```bash
python scripts/fetch_aqi.py          # CPCB hourly AQI history (about 18 MB, not committed)
python scripts/fetch_weather.py      # ERA5 weather for 9 cities (resumable)
python scripts/prepare_data.py       # city-hourly table and coverage report
python -m vayuwise.train             # about 8 minutes on a laptop CPU
python -m vayuwise.backtest          # Track Record data and decision backtest
```

Checks: `python -m pytest --ignore=tests/e2e --cov=vayuwise`, `ruff check vayuwise tests scripts`,
`mypy`. Browser tests: start the server, then
`VAYUWISE_URL=http://127.0.0.1:8000 python -m pytest tests/e2e`. With Docker:
`docker build -t vayuwise . && docker run -p 7860:7860 vayuwise`.

**Deploy:** the repo includes a [`render.yaml`](render.yaml) blueprint (Render → New → Blueprint).
`GET /api/v1/health` and `GET /api/v1/health/upstreams` report the service and its data sources.

## Data sources and attribution

- Contains data derived from CPCB via [Vonter/india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi), licensed [ODbL](https://opendatacommons.org/licenses/odbl/1.0/). The raw file is not redistributed.
- Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
- Breathing rates: US EPA Exposure Factors Handbook (2011), Table 6-2. Clean-air reference: WHO global air quality guidelines (2021), 15 µg/m³ 24-hour PM2.5.
- Fonts: Fraunces, Inter, Noto Sans Devanagari (SIL Open Font License), self-hosted.

## Limitations

City-level only (the mean of a city's CPCB stations, not your street); live station readings
cannot be reached from the free host, so you can type one in (the official data.gov.in API was
tested as a route but was returning server errors on 5 Dec 2026); AQI recomputed from raw pollutant
readings differs from CPCB's official AQI by 20.5 points on average (2023, correlation
0.898), so it is not used ([reports/computed_aqi_validation.json](reports/computed_aqi_validation.json));
a modelled CAMS estimate was tested
and failed validation in all 9 cities ([reports/tier2_validation.json](reports/tier2_validation.json));
the model was trained on reanalysis weather but runs on forecasts; PM2.5-equivalent assumes PM2.5
dominates; indoor air is not modelled. More in [MODEL_CARD.md](MODEL_CARD.md).

## Roadmap (not built)

Neighbourhood forecasts with low-cost sensors, pollutant-level models, a live forecast-vs-reality
scoreboard, school and workplace dashboards, WhatsApp alerts and a B2B API.

## More

[MODEL_CARD.md](MODEL_CARD.md) · [docs/DEMO.md](docs/DEMO.md) (60-90 second demo script) ·
[docs/design-notes.md](docs/design-notes.md) · [STATUS.md](STATUS.md)

## License

Code is released under the [MIT License](LICENSE) © 2026 Shriya Patil. Data keeps its own
licences: CPCB-derived data (ODbL) and Open-Meteo weather (CC BY 4.0).
