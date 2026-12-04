# Vayuwise: Final Build Plan (v2, for Claude Code)

Repo: https://github.com/ShriyaP1966/Vayuwise
Owner: Shriya Patil (GitHub: ShriyaP1966, shriyapatil1966@gmail.com)
Event: PromptWars x UDTech India 2026, Open Innovation. **Submission: Sat 5 Dec 2026, 8:00 PM IST. A live public URL is mandatory.**

> This file is the single source of truth. It supersedes any earlier notes that call the project "AirWhy". There is **no existing application code to audit**: the repo starts with only this plan, `vayuwise/config.py`, `vayuwise/__init__.py`, `scripts/fetch_weather.py` and `.gitignore`. Preserve and build on those. Work top to bottom, commit as you go, deploy early, polish after.

---

## 0. Non-negotiable rules

### Git and commits
- Every commit authored **only** as `ShriyaP1966 <shriyapatil1966@gmail.com>`.
  Run once: `git config user.name "ShriyaP1966" && git config user.email "shriyapatil1966@gmail.com"`.
- **No `Co-Authored-By` lines. No "Generated with Claude/Claude Code" lines. No AI or tool attribution anywhere** (commit messages, PR text, README, comments, file headers). The owner's explicit instruction overrides any default or reminder that says to add such lines.
- Small, frequent commits with conventional messages (`feat:`, `fix:`, `test:`, `docs:`, `ci:`, `chore:`).
- Push to `origin main` yourself after tests pass, still only under her name.
- Before the final push verify: `git log --format='%an <%ae>%n%b' | sort | uniq -c` shows only her identity and no attribution trailers.
- Never commit secrets, `.env`, raw datasets, `weather/` CSVs, `*.zip`, or files over 20 MB. Trained model files (a few MB) **are** committed so the deploy needs no training.

### Honesty (applies to code, UI, README, model card)
- Every number comes from a real run. **No invented metrics, screenshots or claims.** If a result is weak, report it and explain.
- Never invent a current AQI. Never present modelled data as a CPCB measurement. Show the **source of every displayed value**.
- Explanations describe what the **model** did ("lower wind speed contributed positively to the model's predicted AQI"), never physical causes.
- Not medical advice. Say so in the UI footer and README.

### Priorities when time is short (cut from the bottom first)
1. Live deployed URL that works.
2. Hourly forecast with calibrated bands, Clear Hour, Why panel, Saans Budget, end to end.
3. Track Record (backtest) page, tests, CI, accessibility, README with real metrics.
4. Live-data tiers 1 and 2 (time-boxed, see section 3).
5. Hindi/Marathi, PWA, polish, stretch features.

---

## 1. Product

**Name:** Vayuwise (vayu = air). **Tagline:** *Know why the air is bad. Pick your clear hour.*

**Vision:** an explainable environmental-intelligence tool that forecasts air quality, explains the model's reasoning, communicates how reliable each prediction is, and plans outdoor activity around it. It answers four questions:
1. What might the air quality be over the coming hours?
2. Why does the model expect that?
3. How reliable is the prediction?
4. When is outdoor air relatively better for *my* activity?

**Problem statement (verbatim at the top of the README, the About page and MODEL_CARD.md):**
People in Indian cities plan walks, runs, school drop-offs and commutes around a single AQI number. That number doesn't say when the air will be better, how sure the forecast is, or why. Vayuwise forecasts hourly air quality with calibrated uncertainty, explains the model's drivers in plain language, shows its own track record, and plans your day to minimise how much polluted air you actually breathe.

**Users:** people in the 9 supported cities who exercise outdoors, commute, have children or elderly relatives, or have asthma or allergies. Daily use, most acute Oct to Feb.

### Study before designing (about 30 min)
Open each in a browser, note layout, hierarchy, tone and gaps; write `docs/design-notes.md` (patterns borrowed, what we do differently). Do not copy assets or layouts verbatim.
- **True AQI** (live CPCB station AQI plus exercise call): https://apps.apple.com/app/id6740210050
- **IQAir AirVisual** (48 h and 7-day forecasts, wind direction, sensitive groups): https://www.iqair.com
- **SAFAR-Air** (IITM Pune / MoES; 1-3 day metro forecasts with advisories)
- **Skymet AQI** (mask, ventilation and exercise advisories)
- **Breathe Easy AQI Forecaster** (hourly forecasts up to 36 h, US-focused)

**Common gap:** they show a number and generic advice. None of the above show *why*, *how sure*, a public *track record*, or a personal *plan*.

### Feature map
| Feature | Table stakes in the field | What we add (free) |
|---|---|---|
| Hourly forecast | yes | **calibrated 80% prediction interval**, with scenario-specific reliability |
| Best time to go out | generic exercise call | **Clear Hour**: lowest-exposure window for your activity and duration |
| Reasons | rare | **Why panel**: SHAP drivers per hour, optional LIME second view |
| Reliability | none | **Track Record**: forecast vs observed, errors by horizon/city/pollution range, interval coverage, where it struggles |
| Planning | none | **Saans Budget** (signature feature, section 2) |
| Advice | generic categories | profile-aware (child, elder, asthma, runner, commuter), rule-based from CPCB bands |
| Sharing | none | share card and `.ics` calendar export of clear hours (client-side) |
| Reach | mostly English | English / Hindi / Marathi, read-aloud, offline PWA |
| Trust | opaque | model card, labelled data sources, attribution |

---

## 2. Signature feature: **Saans Budget** ("saans" = breath; your day has a breathing budget)

Instead of "what is the AQI?", it asks "**how much polluted air will my plan make me breathe?**" Inhaled dose is concentration x breathing rate x time; a 45-minute evening run in winter can outweigh the rest of the day. Reference apps don't model this.

1. User adds up to 6 activities for tomorrow (sleep, desk work, walk, brisk walk, jog, run, cycling, commute) with start time and duration, and marks which are movable and within what time limits.
2. For each hour take the forecast AQI median and p10/p90.
3. Convert AQI to a **PM2.5-equivalent concentration** by inverting the CPCB PM2.5 breakpoint table. **State the assumption** (PM2.5 treated as the dominant pollutant) in an info tooltip and the README; label results "PM2.5-equivalent".
4. **Dose = concentration x ventilation rate (L/min) x minutes.** Provisional ventilation table (**verify against the US EPA Exposure Factors Handbook and cite**): sleep about 5, rest about 7-8, light walk about 20, brisk walk about 28, jog about 45, run about 60, cycling about 40.
5. **Budget reference** = a person at rest all day breathing air at the **WHO 2021 24-hour PM2.5 guideline (15 ug/m3)** (verify on WHO's site, cite). Show the plan's dose as **% of that budget** with a band from p10/p90.
6. **Optimiser:** for each movable activity suggest the start time that minimises dose, e.g. "Move your run from 6:00 PM to 6:30 AM: 142% to 61% of budget", with a before/after bar.
7. Plain-language explanation in the selected language; never imply medical precision.

**Honest evaluation (README and model card):** backtest on held-out 2023 comparing dose for (a) habitual fixed time, (b) random in-window hour, (c) Vayuwise recommendation chosen from *forecasts*, (d) oracle best hour from *actual* AQI. Report mean % exposure avoided and gap to oracle, per city and overall, with bootstrap confidence intervals.

---

## 3. Data (verified in advance; do not re-research these two)

### AQI history (ground truth and training target)
- Hourly CPCB AQI 2017-2023, one row per station-day with 24 hourly columns:
  `https://raw.githubusercontent.com/Vonter/india-cpcb-aqi/main/data/cpcb-aqi.csv.gz` (about 17.9 MB).
  Columns: `Station ID, State, City, Station Name, Date, 00:00:00 ... 23:00:00`.
  Build **city-hourly = mean across the city's stations** (group by `City` and `Date`; the `Station ID` column has too few distinct values to group on).
- This is already CPCB's **official hourly AQI**; do not recompute it for ground truth.
- Coverage is near complete 2018-2023 for the chosen cities; Kolkata and Pune are thinner in 2018-2019, so handle gaps explicitly and report counts.
- **Licence ODbL:** attribute "Contains data derived from CPCB via Vonter/india-cpcb-aqi (ODbL)" in README and footer. Do not redistribute the raw file.
- A repo snapshot of 15-minute data ends 31 Dec 2025, so it is **not a live source**. The long 15-minute history (with pollutants and measured weather) is in the repo's GitHub Releases; optional, not needed for the MVP.

### Weather
- **Training:** Open-Meteo Historical (ERA5), hourly, IST, 2018-2023, 9 cities, via `python scripts/fetch_weather.py` (stdlib only, resumable, writes `data/raw/weather/<city>.csv`). If Shriya supplies `weather.zip`, unzip it into `data/raw/weather/`.
- **Serving:** Open-Meteo Forecast API, same variables, `timezone=Asia/Kolkata`, called at request time, cached 30 min.
- Variables: `temperature_2m, relative_humidity_2m, dew_point_2m, precipitation, surface_pressure, cloud_cover, wind_speed_10m, wind_direction_10m, shortwave_radiation`.
- Free for non-commercial use, CC BY 4.0: attribute "Weather data by Open-Meteo.com"; note a paid plan or self-hosting for any startup use.
- Training uses reanalysis, serving uses forecasts (known "perfect-prognosis" gap): state it in the model card.

### Cities
Delhi, Mumbai, Pune, Bengaluru, Hyderabad, Chennai, Kolkata, Lucknow, Ahmedabad (see `config.py`). **Forecasts are city-level**, not station-level; say so in the UI and model card.

### Splits (chronological, no shuffling)
Train 2018-01-01..2021-12-31; calibration 2022; **test 2023, touched only for final reporting**.

### Current-AQI tiers (the source of every value is always visible)
**Tier 1: CPCB station observation (time-boxed investigation, 60 min).** Test real endpoints for a live, key-less or free-key source and judge format, update frequency, missing values, access limits and terms. Candidates (unverified; test each): CPCB's data-repository portal endpoints, the data.gov.in CPCB real-time AQI dataset (free API key), OpenAQ v3 (free API key). If a source is reliable *from the deployed host*, show: station name, distance from the city centre, observation timestamp, freshness, and the label "observed station reading, not your doorstep". If a key is needed, ask Shriya to create it and set it as a host secret (never commit it). **If no source passes, ship without Tier 1 and say so in the README.**

**Tier 2: modelled estimate (Open-Meteo Air Quality API, CAMS).** Label "modelled estimate, not a measurement" and name the source. Because it has only PM2.5, PM10, NO2, SO2, CO and O3 (no NH3 or Pb), any AQI from it is **"model-derived approximate AQI"**, never "official". **Enable it per city only if a validation passes**: compare Open-Meteo AQ archive (available from roughly mid-2022) with CPCB, fit a simple per-city bias correction on 2022, report 2023 error and correlation; disable for a city if correlation is below 0.6 or errors are large.

**Tier 3: user-entered AQI or no anchor.** Optional field ("from CPCB or any app you trust"). With no anchor the model still forecasts from weather and seasonality, **only because that scenario is validated** (the model is trained with anchors masked in about 35% of rows and evaluated and calibrated separately per scenario). The UI never shows a climatology value as if it were the current AQI. If a scenario cannot be validated for a city, say a reliable forecast can't be produced for it.

### India-specific AQI methodology (module `vayuwise/aqi.py`)
Implement CPCB National AQI: sub-index by piecewise-linear interpolation over each pollutant's breakpoints; overall AQI = the maximum sub-index; pollutants PM10, PM2.5, NO2, SO2, CO, O3, NH3, Pb. **Verify against CPCB's official technical document before coding**, including: concentration breakpoints per category, averaging periods (as I recall: 24-hour average for PM10, PM2.5, NO2, SO2, NH3, Pb; 8-hour maximum for CO and O3), and the data-sufficiency rule (as I recall: a minimum number of pollutants including PM2.5 or PM10, and enough hours of data per average). Rules:
- Never treat missing pollutants as zero. Never output an "official" AQI when sufficiency isn't met; return a labelled approximation or nothing.
- Keep pollutant concentration and AQI types distinct (no mixing units).
- Unit-test against worked examples from the CPCB document, plus Hypothesis round-trip tests for AQI to PM2.5 conversions.
- Never substitute Open-Meteo's European or US AQI for the National AQI.

---

## 4. Machine learning spec

**Task:** from a forecast origin, predict hourly city AQI for the next 36 hours with an 80% prediction interval.

- **Origins:** 06:00, 12:00, 18:00, 20:00 IST daily (`origin_hour` is a feature); serve from the latest origin at or before now. **Horizons** 1-36 h in one direct multi-horizon model (`horizon` as a feature).
- **Features (only what is knowable at the origin; write a leakage test that fails if any feature uses data after the origin):**
  - AQI anchors, maskable together: `aqi_at_origin`, rolling means of the last 6 h and 24 h, 24-h change; plus city-month-hour **climatology** (from training years only) and city (categorical). Anchors older than a freshness limit count as missing.
  - Weather at the target hour and summaries: wind speed and direction, humidity, temperature, dew-point depression, 3-h pressure tendency, 6-h rain sum, shortwave radiation.
  - Calendar: hour, day of week, month, **Diwali window flag** (verify dates 2018-2026 from an authoritative source), crop-residue burning season flag (Oct-Nov, north India).
- **Models:** LightGBM; Random Forest as a baseline model alongside simple baselines (persistence from anchor, climatology). No deep learning.
- **Uncertainty:** LightGBM quantile regression (q=0.1, 0.5, 0.9) plus **conformalised quantile regression** calibrated on 2022, **calibrated separately per scenario (anchor full / single / none) and per horizon band**, so any widening is evidence-based and not arbitrary. Report empirical 2023 coverage per scenario (target about 80%) and mean width. Use the term **prediction interval** (not confidence interval). If calibration is poor for a scenario/city, say so in the UI.
- **Metrics (real, from 2023 test):** MAE, RMSE, R2 where meaningful; by horizon band (1-6, 7-12, 13-24, 25-36 h), by city, by pollution range (CPCB categories), by anchor scenario; interval coverage and width; pinball loss; vs baselines. If the model doesn't beat a baseline somewhere, investigate and report it. Commit `reports/metrics.json` and `MODEL_CARD.md`.
- **Reproducibility:** fixed seeds, `make train`, pinned requirements, under 15 minutes on a laptop CPU.

### Explainability
- **SHAP** (`TreeExplainer`) on the median model is the primary method, computed on the **actual forecast inputs**. Group features into drivers: *Current level, Typical for this season/time, Wind, Humidity & rain, Temperature & sunlight, Time of day, Festival/crop-burning season*. Show signed contributions in AQI points, and **how drivers change across forecast hours** (e.g. a small-multiples strip across the 36 hours).
- **LIME** is an optional second view, labelled "second method". **SHAP/LIME difference is not a measure of uncertainty and must never be used or described as one.** Optionally show an info-only "explanation consistency" note, with wording that makes that clear.
- Plain-language text comes from templates (en/hi/mr) filled only with numbers from SHAP/LIME. **No free-text generation.** Add a test that rejects causal wording ("caused", "due to", "because of") in templates.
- Efficiency: compute SHAP/LIME only for the selected hour(s); LIME about 500 samples; threadpool; cache by `(city, origin, hour, input hash)`. Targets: forecast p95 under 800 ms warm, explain under 3 s.

---

## 5. Track Record (trust feature: "Forecast vs Reality")

**Phase A (required, must ship): historical backtest.** From the 2023 test period, with matched timestamps (IST) and the same origin and horizon definitions as serving, show:
- Predicted vs observed AQI for a chosen city/date (line + band), absolute error, and whether the observation fell inside the interval.
- Error by horizon, by city, by pollution range, by anchor scenario; interval coverage; vs baselines.
- **Where it performs well and where it struggles** (auto-generated from the numbers, e.g. worst city/horizon, severe-pollution days).
- Clear label: "Historical backtest on 2023 data, not live results." Never claim accuracy beyond what these numbers show.

**Phase B (stretch, only after the deploy is verified and everything above passes): live logging.** Store each served forecast with: city, creation timestamp, target date and hour, predicted AQI, interval, anchor tier/source metadata, model version. Reconcile later against observations from Tier 1 only (appropriately matched timestamps; account for station distance and modelled-vs-measured differences). Free hosts have ephemeral disks, so this needs an external free database or a persistent volume; if it is not built, the page shows an honest empty state ("live evidence collecting from <date>") and the schema stays documented in the README.

---

## 6. Architecture and repo layout

Single deployable service: **FastAPI** serving the JSON API and the static front end.

```
Vayuwise/
  README.md  MODEL_CARD.md  PLAN.md  LICENSE (MIT, code)  Makefile
  requirements.txt (pinned)  Dockerfile  .dockerignore  .env.example
  .github/workflows/ci.yml
  scripts/fetch_weather.py  scripts/prepare_data.py
  vayuwise/ config.py data.py features.py train.py calibrate.py backtest.py
            explain.py budget.py recommend.py aqi.py live.py i18n.py schemas.py api.py
  models/ (committed)   reports/ (metrics.json, backtest.json, plots)
  web/ (index.html, css, js, icons, manifest, service worker, locales/)
  docs/ (design-notes.md, DEMO.md)
  tests/ (unit, api, e2e)
```

**API (versioned, Pydantic-validated):**
- `GET /api/v1/cities`
- `POST /api/v1/forecast` `{city, current_aqi?}` returns hourly p10/p50/p90 for 36 h, anchor tier and source labels, freshness, scenario reliability info, model version
- `POST /api/v1/explain` `{city, hour, current_aqi?}` returns SHAP drivers (and optionally LIME), template keys
- `POST /api/v1/plan` `{city, activities[], current_aqi?, profile?}` returns Saans Budget % with band, optimiser before/after
- `GET /api/v1/track-record` (+ `?city=&date=`) returns backtest series and summary tables
- `GET /api/v1/health`, `GET /api/v1/model` (version, training window, metrics summary)

---

## 7. UI / UX spec: natural, calm, professional

**Feel:** a field-notes / botanical look: calm, earthy, trustworthy, not a neon dashboard. Mobile-first, generous spacing, one primary action per card.

**Palette (CSS variables; light "Morning" and dark "Dusk"):**
- Paper `#F6F3EC` / dark `#14201B`; surface `#FFFFFF` with `#E3DED2` borders / dark `#1C2B25`; ink `#1F2A24` / dark `#E8EDE6`
- Moss (primary) `#3E6B4F`; clay (accent) `#B5653A`; sky `#5E8CA6`; sand `#D9C9A3`
- CPCB category colours, muted but distinct (Good, Satisfactory, Moderate, Poor, Very Poor, Severe): `#4F8F5B, #9DB35B, #D8B94A, #D98E3F, #C4553F, #8A2F3C`. **Never rely on colour alone**: each category has a text label plus an icon or pattern.
- Automated **WCAG 2.2 AA contrast** checks (4.5:1 body, 3:1 large/UI) in both themes.

**Type:** humanist serif headings (e.g. Fraunces) + clean sans (Inter or Source Sans 3); Noto Sans Devanagari for Hindi/Marathi. **Self-host fonts**; system fallbacks.

**Sections (single page, deep-linkable; Track Record may be its own route):**
1. **Header:** logo, searchable city picker, language switch, theme toggle.
2. **Hero "Next 36 hours":** median line + shaded 80% band, category background bands, markers for now and Clear Hour. Hand-built SVG with `role="img"`, a text summary, and a **data-table toggle** for screen readers. A **data-source chip** shows tier (observed / modelled / user-entered / none).
3. **Clear Hour card:** activity and duration chooser, best window, how much better than the worst window, reliability (narrow or wide band, with the validated reason).
4. **Why panel:** SHAP driver bars with plain sentences; strip showing how drivers change across hours; optional LIME view; "How we know" disclosure in simple words.
5. **Saans Budget planner:** add activities, live budget meter with band, before/after optimiser, **.ics export** and **share card**.
6. **Advice by profile**, rule-based from CPCB category descriptions (cite).
7. **Track Record:** the Phase A views from section 5.
8. **Trust footer:** data sources and attribution (CPCB via Vonter ODbL, Open-Meteo), model card link, not medical advice, "modelled vs measured" statement.

**States and interaction:** skeleton loaders, clear error and offline states ("Showing saved forecast from 14:05"), no layout shift, `prefers-reduced-motion` respected, 44 px touch targets.

**Accessibility (target 100):** semantic landmarks, one `h1`, labelled controls, visible focus, full keyboard use, `aria-live` for results, skip link, text alternatives for every chart, `lang` switching, **read-aloud** via the Web Speech API as progressive enhancement. axe-core and Lighthouse in CI.

**Performance:** under 150 KB JS (plain ES modules or Preact), inline critical CSS, compression and cache headers, Lighthouse mobile at least 90 in all four categories.

**PWA:** manifest, icons, service worker caching the shell and last successful forecast.

---

## 8. Quality gates (target 100 on each scored dimension)

| Dimension | Concrete requirements |
|---|---|
| **Code quality** | Typed Python (mypy clean), ruff + black, small modules, docstrings on public functions, config in one place, no dead code, architecture diagram in README |
| **Security** | Enum/bounded validation; rate limiting (slowapi); strict CORS; CSP, HSTS, X-Content-Type-Options, Referrer-Policy; only fixed upstream hosts (no SSRF); timeouts and retries; no accounts, no tracking, no user data stored; non-root Docker; `pip-audit` in CI; secrets only as host env vars; safe error messages |
| **Efficiency** | Cached upstream calls, lazy SHAP/LIME, models loaded once, async IO, compression, p95 targets above, a recorded load test (`locust` or `hey`) |
| **Testing** | Unit tests (AQI maths, dose, optimiser, features, i18n), **leakage test**, Hypothesis property tests, API contract tests with upstream mocked, model sanity tests (beats baseline, coverage within tolerance per scenario), template-wording test, Playwright e2e + axe; coverage at least 85% shown in CI |
| **Accessibility** | Section 7; axe zero violations; Lighthouse a11y 100 |
| **Problem alignment** | Problem statement verbatim in README, About and MODEL_CARD; a table mapping each feature to the problem; demo follows problem, solution, evidence |

CI (`.github/workflows/ci.yml`): lint, type-check, tests with coverage, Docker build, e2e + axe on the built container, `pip-audit`; badge in README.

---

## 9. Deployment (live public URL required)

- One `Dockerfile` (slim Python, non-root, `uvicorn` with 1-2 workers) serving API and `web/`. Models are committed, so no training at build time.
- **Target:** Hugging Face Spaces (Docker SDK, free) **or** Render (free web service); pick the faster to set up, keep the other as fallback. Avoid Cloud Run (needs billing).
- `/api/v1/health` endpoint, a light warm-up, and a documented cold-start behaviour.
- No secrets by default (Open-Meteo is key-less). Any added key goes in `.env.example` (placeholder) and host secrets.
- **A working deploy must exist by 4:00 PM IST**; redeploy after each major feature.
- **Things you cannot do alone:** logging in to the host and connecting the GitHub repo. At that step **stop and give Shriya exact click-by-click steps**, then continue as soon as she confirms.
- Verify **against the live URL**: all 9 cities forecast; explain, plan and track-record work; offline fallback works; security headers present; Lighthouse and axe pass. Record the final URL in the README.

---

## 10. Timeline (IST, 5 Dec 2026; keep the order)

| When | Milestone |
|---|---|
| Start | Fetch weather (or unzip `weather.zip`), `prepare_data.py`, sanity checks, scaffold + CI, commit |
| +1 h | **Tier 1 time-box** (test live CPCB endpoints in parallel with data prep); decide keep or drop |
| +2 h | Features, leakage test, baselines, first model + metrics |
| +3.5 h | Quantile + per-scenario CQR calibration, SHAP, optional LIME, save `models/` |
| +4.5 h | API with live Open-Meteo clients (mock-tested), Saans Budget + optimiser, backtest + Track Record data |
| +6.5 h | UI v1 against the real API; **first deploy** |
| ~12 PM | Tier 2 validation (keep or disable per city), i18n (hi/mr), PWA |
| ~2 PM | Tests, a11y and Lighthouse fixes, security headers, load test |
| **4 PM** | **Deploy verified on the live URL** |
| 4-7 PM | README with real metrics and screenshots, MODEL_CARD, `docs/DEMO.md`, polish; Phase B live logging only if everything above is green |
| 7 PM | Final verification, final push, submit before 8 PM |

---

## 11. Definition of done and submission checklist
- [ ] Live URL works on mobile and desktop, all 9 cities
- [ ] README: problem statement, screenshots, architecture, **real** metrics, limitations, data attribution, run and deploy instructions, live link
- [ ] `MODEL_CARD.md`: data, splits, features, metrics, per-scenario calibration, known failure modes (distribution shift, reanalysis vs forecast, station-mix changes, mean-over-stations, city-level only)
- [ ] `reports/` holds the actual metrics and backtest outputs referenced in the README
- [ ] Tests green in CI; coverage at least 85%; axe zero violations; Lighthouse at least 90 (a11y 100)
- [ ] Git history authored only by Shriya, no AI attribution, no secrets or raw data
- [ ] 60-90 s demo script in `docs/DEMO.md`: problem, a live city, Clear Hour, Why panel, Saans Budget before/after, Track Record evidence
- [ ] Follow the UDTech India LinkedIn and Instagram pages (event requirement; Shriya does this manually)

## 12. Risks and responses
- **Data downloads blocked or rate-limited:** the fetch script is resumable with polite delays; if weather can't be obtained in time, ship the anchor + calendar variant honestly labelled and drop weather drivers from the Why panel.
- **Weak skill at long horizons:** report it honestly; emphasise calibration and decision value (backtest) rather than raw accuracy.
- **No reliable live CPCB source:** ship tiers 2/3 only, and say so.
- **Free-host cold starts:** friendly loading state and a cacheable shell.
- **Scope creep:** anything outside the priority list waits until all gates pass.

## 13. Startup roadmap (short README section; do not claim it is built)
Station- and neighbourhood-level forecasts with low-cost sensors, pollutant-level models, live forecast-vs-reality scoreboard, school and workplace dashboards, WhatsApp alerts, paid weather/air-quality data plan, B2B API for fitness and schooling apps.

---

## Appendix: fixed configuration (already in `vayuwise/config.py`)
- Weather variables, splits, quantiles (0.1, 0.5, 0.9), nominal coverage 80%, anchor mask rate 0.35, seed 42 (adjust origins/horizons in config to match section 4: origins 06/12/18/20, horizons 1-36).
- CPCB AQI categories: Good 0-50, Satisfactory 51-100, Moderate 101-200, Poor 201-300, Very Poor 301-400, Severe 401-500.
- CPCB 24-h PM2.5 breakpoints (ug/m3), **to verify against the CPCB document**: 0-30, 31-60, 61-90, 91-120, 121-250, 250+.
