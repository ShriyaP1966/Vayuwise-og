# Vayuwise build status (paused 5 Dec 2026, ~03:30 IST)

**Live URL: https://vayuwise.onrender.com** (deployed, verified). Deadline: submission Sat 5 Dec 2026,
8:00 PM IST with a live URL; a working deploy was required by 4:00 PM IST and already exists.

## Done (by PLAN.md section)

- **§0 Git:** every commit by `ShriyaP1966 <shriyapatil1966@gmail.com>`, no attribution trailers.
  No data, `.venv`, secrets or files over 20 MB committed.
- **§3 Data:** CPCB hourly AQI 2017-2023 + ERA5 weather 2018-2023 downloaded; `scripts/prepare_data.py`
  builds city-hourly means (`reports/data_coverage.json`). CPCB AQI module `vayuwise/aqi.py`
  (breakpoints checked against the CPCB 2014 table as published on Arthapedia, sufficiency rule, Hypothesis tests).
- **§4 ML:** features with leakage tests (`features.py`), LightGBM q10/q50/q90 on the residual from a
  baseline, conformal calibration per anchor scenario × horizon band (`calibrate.py`, `model.py`,
  `train.py`), RF/persistence/climatology baselines, `reports/metrics.json`. SHAP + optional LIME
  (`explain.py`), en/hi/mr templates (`i18n.py`).
- **§2 Saans Budget:** `budget.py` (EPA EFH 2011 rates, WHO 15 µg/m³ budget, optimiser); decision
  backtest in `reports/backtest.json`.
- **§5 Track Record Phase A:** `backtest.py`, `reports/backtest/<city>.json`, auto-generated insights,
  anchor-lag check.
- **§6 API:** FastAPI `/api/v1/{cities,forecast,explain,plan,track-record,health,health/upstreams,model}`.
- **§7 UI:** `web/` single page (forecast chart, Clear Hour, Why panel, Saans Budget with .ics and
  share card, advice, Track Record, About), en/hi/mr, read-aloud, themes, PWA/offline fallback.
- **§8 Quality:** ruff/black/mypy clean; 114 unit/API tests, 92% coverage; 14 Playwright + axe e2e
  tests pass locally, in CI and on the live URL; Lighthouse mobile (live) 94/100/100/100; load test
  in `reports/loadtest.md`; CI green (`.github/workflows/ci.yml`).
- **§9 Deploy:** Render free web service from `render.yaml` (auto-deploys on push to main).
- **§11 Docs:** README (real metrics, screenshots, architecture, limitations), MODEL_CARD.md,
  `docs/design-notes.md`, `docs/DEMO.md`.

## In progress / half-finished

- Nothing half-written in the repo. A Tier 2 (Open-Meteo CAMS) feasibility probe had just started
  (archive request returned HTTP 200; no code or files written).

## Not started (PLAN.md order)

1. **§3 Tier 2 modelled estimate** (CAMS): validate per city (bias-correct on 2022, enable only if
   2023 correlation ≥ 0.6), then fetch it in the browser like weather. README says "not built".
2. **§5 Phase B live logging** (needs an external free database). README documents the schema; the
   Track Record page says live tracking is not running.
3. **§11** Follow the UDTech India LinkedIn and Instagram pages and submit (Shriya, manually).

## Data status

- `data/raw/cpcb-aqi.csv.gz` (17,883,357 bytes) present.
- Weather: all 9 of 9 present in `data/raw/weather/` (ahmedabad, bengaluru, chennai, delhi,
  hyderabad, kolkata, lucknow, mumbai, pune; 52,584 rows each). No download is pending.
- To re-download if needed (both resumable/skip existing): `python scripts/fetch_aqi.py`,
  `python scripts/fetch_weather.py`, then `python scripts/prepare_data.py`.

## Environment

- Python 3.14.7, venv at the repo root: `.venv\Scripts\activate` (PowerShell/cmd) or
  `source .venv/Scripts/activate` (Git Bash). Packages pinned in `requirements.txt`; Playwright
  1.65.3 and axe-playwright-python 0.1.10 are installed in the venv for e2e only.
- Tests: `python -m pytest --ignore=tests/e2e --cov=vayuwise`; lint: `ruff check vayuwise tests scripts`,
  `black --check vayuwise tests scripts`, `mypy`.
- E2E: start `uvicorn vayuwise.api:app --port 8765`, then
  `VAYUWISE_URL=http://127.0.0.1:8765 python -m pytest tests/e2e` (or point at the live URL).
- Retrain: `python -m vayuwise.train` (~8 min), then `python -m vayuwise.backtest`.

## Known problems and decisions

- **Hosting limits:** from Render, Open-Meteo returns HTTP 429 and the CPCB feed times out. Weather
  is therefore fetched by the visitor's browser and validated by the API; live CPCB station
  readings (Tier 1) are unavailable on the live site (users can enter a reading).
  Check with `GET /api/v1/health/upstreams`.
- Hugging Face Docker Spaces need a PRO subscription (402), so Render was used. Decision for
  Shriya only if faster hosting is wanted (HF PRO ~$9/month; `scripts/deploy_hf.sh` is ready).
- Model weak spots (reported in README/model card): persistence as good or better with one reading
  in Pune and Hyderabad; Severe-hour band coverage 60.6%; no-reading coverage under 70% in Pune and
  Lucknow (the app refuses that forecast and asks for a reading).
- Diwali dates for 2019 and 2020 not confirmed from a primary source.
- Lighthouse desktop preset could not record a trace (NO_NAVSTART); mobile run is reported.
- No failing tests.

## NEXT STEP when resuming

Decide whether to build Tier 2 (PLAN §3) in the time left; if yes, start with the validation:
fetch Open-Meteo CAMS hourly pm2_5, pm10, no2, so2, co, o3 for the 9 cities (archive starts in
2022), compute an approximate AQI with `vayuwise/aqi.py`, fit a per-city bias correction on 2022,
report 2023 correlation and MAE vs CPCB, and enable only cities with r ≥ 0.6. Otherwise go straight
to final verification on the live URL and submission before 8:00 PM IST.
