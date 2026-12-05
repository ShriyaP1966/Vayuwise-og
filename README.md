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

**One AQI number doesn't tell you when the air will be better, how sure that is, or why; Vayuwise
does, for 9 Indian cities, hour by hour.**

**Live app: https://vayuwise.onrender.com** · Submission for **PromptWars x UDTech India 2026**
(Open Innovation) · Not medical advice.

![Vayuwise home page with a live forecast preview for Delhi](docs/screenshots/home.png)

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
- **No live station readings on the free host:** CPCB's feed does not answer the host, and the
  official data.gov.in API returned server errors when tested (5 Dec 2026), so you type a reading in.
- **Recomputing AQI from raw pollutant readings is not close enough to CPCB's official AQI** to use
  (2023: MAE 20.5, correlation 0.898; [reports/computed_aqi_validation.json](reports/computed_aqi_validation.json)),
  and a modelled CAMS estimate failed validation in all 9 cities ([reports/tier2_validation.json](reports/tier2_validation.json)).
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

- **Tests:** 126 unit and API tests (AQI maths, dose, optimiser, leakage, calibration, locale
  parity, API contracts with upstreams mocked) at 91% coverage, plus 21 Playwright + axe browser
  tests: every page with zero accessibility violations in English, Hindi and Marathi, all 9
  cities, read-aloud stop, mobile layout and the offline fallback. They run in CI against the
  built container and pass against the live site. `scripts/check_links.py` checks every route and link.
- **Lighthouse (mobile):** live Forecast tab 97 performance, 100 accessibility, 100 best
  practices, 100 SEO; CI reports the scores on every push.
- **Latency on the free host:** see [reports/loadtest.md](reports/loadtest.md).
- **Security:** strict Content Security Policy, HSTS and other headers, validated and bounded
  inputs, rate limiting, fixed upstream hosts only, no accounts or tracking, non-root container,
  `pip-audit` in CI.

Run the checks: `python -m pytest --ignore=tests/e2e --cov=vayuwise`,
`ruff check vayuwise tests scripts`, `mypy`; browser tests: start the server, then
`VAYUWISE_URL=http://127.0.0.1:8000 python -m pytest tests/e2e`.

**Translations:** a reviewer can correct [docs/translation-review.csv](docs/translation-review.csv)
and apply it with `python scripts/i18n_review.py apply`.

## Why we built it

> People in Indian cities plan walks, runs, school drop-offs and commutes around a single AQI number. That number doesn't say when the air will be better, how sure the forecast is, or why. Vayuwise forecasts hourly air quality with calibrated uncertainty, explains the model's drivers in plain language, shows its own track record, and plans your day to minimise how much polluted air you actually breathe.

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
