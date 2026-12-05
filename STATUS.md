# Vayuwise build status (updated 5 Dec 2026, ~19:45 IST: final round done)

**Live URL: https://vayuwise.onrender.com** (deployed and verified). Submission window now closes at
midnight IST; see `docs/READINESS.md` for the full checklist with evidence.

## Final round (5 Dec 2026 evening)

- **Live CPCB readings via data.gov.in: NOT DONE.** The official API returned HTTP 502 for every
  request from 17:51 to 19:24 IST (probed every 5 minutes), so it could not be tested or used.
  The site still asks for a typed reading where needed.
- **Computed AQI validation: done.** AQI recomputed from 2023 15-minute pollutant readings vs CPCB's
  official hourly AQI: MAE 20.5, r 0.898 (`reports/computed_aqi_validation.json`). Not used as a
  model input or training target.
- **Live Track Record and retraining on 2024-2025: NOT DONE** (both depended on the above).
- **Done:** friendly "needs a current reading" panel for Pune and Lucknow (3 languages);
  `docs/translation-review.csv` + `scripts/i18n_review.py`; Lighthouse in CI; pre-publication audit
  (no secrets, no raw data, largest file about 3 MB); LinkedIn post draft (`docs/LINKEDIN_POST.md`).
- **Keep-alive:** an UptimeRobot monitor (set up by Shriya) pings `/api/v1/health` every 5 minutes.
- **Open for Shriya:** make the repository public (the site's three GitHub links 404 until then);
  native-speaker review of Hindi and Marathi; follow UDTech India; submit.

## UI v2 (5 Dec 2026 afternoon)

- Known-good state tagged `v1-stable` (b8fd733); work done on branch `ui-v2`, merged to `main`.
- Tabbed site: Home (live preview), Forecast, Why, Shwaas Budget, Compare, Track Record, Health Guide,
  About, plus FAQ, Help and Contact, Privacy, Terms; wide 12-column layout; labelled header
  controls; mobile menu; multi-column footer with resources and disclaimer.
- Fixes: read-aloud stop/pause/cancel; every string in Hindi and Marathi (Track Record insights now
  keys + parameters); Why strip rebuilt (no clipped labels); "How we know" and "Assumptions" filled;
  Shwaas Budget Today/Tomorrow with future hours only, next-best alternative and an unusual-reading
  note; chart legend replaces on-plot labels.
- New: `/api/v1/compare` (all 9 cities, one request), calibration and error-by-horizon charts, CSV
  download, last-updated line.
- Verified on the live URL: 20/20 Playwright + axe tests (every tab, three languages, read-aloud
  stop, mobile, offline); Lighthouse live Home 97/100/100/100; Forecast tab 93/100/100/100 locally
  (live hash URL could not be traced by Lighthouse).
- **Open decision for Shriya:** the GitHub repository is private, so the model card, source code and
  issues links on the site return 404 for visitors. Make it public (GitHub → Settings → General →
  Danger Zone → Change visibility) if judges should see the code; the links then work as written.
- Not done: PWA install prompt (optional extra).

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
- **§2 Shwaas Budget:** `budget.py` (EPA EFH 2011 rates, WHO 15 µg/m³ budget, optimiser); decision
  backtest in `reports/backtest.json`.
- **§5 Track Record Phase A:** `backtest.py`, `reports/backtest/<city>.json`, auto-generated insights,
  anchor-lag check.
- **§6 API:** FastAPI `/api/v1/{cities,forecast,explain,plan,track-record,health,health/upstreams,model}`.
- **§7 UI:** `web/` single page (forecast chart, Clear Hour, Why panel, Shwaas Budget with .ics and
  share card, advice, Track Record, About), en/hi/mr, read-aloud, themes, PWA/offline fallback.
- **§8 Quality:** ruff/black/mypy clean; 114 unit/API tests, 92% coverage; 14 Playwright + axe e2e
  tests pass locally, in CI and on the live URL; Lighthouse mobile (live) 94/100/100/100; load test
  in `reports/loadtest.md`; CI green (`.github/workflows/ci.yml`).
- **§9 Deploy:** Render free web service from `render.yaml` (auto-deploys on push to main).
- **§11 Docs:** README (real metrics, screenshots, architecture, limitations), MODEL_CARD.md,
  `docs/design-notes.md`, `docs/DEMO.md`.

## In progress / half-finished

- Nothing. The working tree is clean and pushed.

## Resolved since the pause

- **§3 Tier 2 (CAMS):** built and validated with `scripts/validate_tier2.py`
  (`reports/tier2_validation.json`). It failed in all 9 cities (2023 correlation 0.25-0.71; the
  two cities above 0.6 failed the error or coverage checks), so it stays disabled, as PLAN.md
  requires. Documented in README and MODEL_CARD.
- **§5 Phase B live logging:** not built, on purpose: it needs Tier 1 observations to reconcile
  against, and the CPCB feed is unreachable from Render. README documents the schema; the Track
  Record page says live tracking is not running.

## Left for Shriya (manual, before 8:00 PM IST)

1. Follow the UDTech India LinkedIn and Instagram pages (event requirement).
2. Submit: live URL https://vayuwise.onrender.com and repo https://github.com/ShriyaP1966/Vayuwise.
3. Open the live URL about a minute before any demo (free host sleeps after 15 idle minutes);
   demo script in `docs/DEMO.md`. Live station readings are unavailable on this host, so type a
   current AQI (e.g. from airquality.cpcb.gov.in) into the reading box during the demo.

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

Nothing required. Optional, only if time allows: repeat the final check on the live URL
(`VAYUWISE_URL=https://vayuwise.onrender.com python -m pytest tests/e2e`), then submit before
**8:00 PM IST, Sat 5 Dec 2026**. The 4:00 PM working-deploy requirement is met.
