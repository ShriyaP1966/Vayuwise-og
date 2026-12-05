# Model card: Vayuwise hourly AQI forecaster (v1.0.0)

> People in Indian cities plan walks, runs, school drop-offs and commutes around a single AQI number. That number doesn't say when the air will be better, how sure the forecast is, or why. Vayuwise forecasts hourly air quality with calibrated uncertainty, explains the model's drivers in plain language, shows its own track record, and plans your day to minimise how much polluted air you actually breathe.

## Intended use

- Hourly, **city-level** forecasts of CPCB National AQI for the next 36 hours in Delhi, Mumbai,
  Pune, Bengaluru, Hyderabad, Chennai, Kolkata, Lucknow and Ahmedabad, with an 80% prediction
  interval, for planning outdoor activity.
- Not for: street- or station-level exposure, regulatory use, health decisions or medical advice.
  Forecasts are model output, not CPCB measurements.

## Data

| Source | Use | Licence |
|---|---|---|
| CPCB official hourly AQI, 2017-2023, via Vonter/india-cpcb-aqi | Target and anchors; city value = mean across the city's reporting stations; values > 500 clipped to 500; non-positive treated as missing | ODbL |
| Open-Meteo Historical (ERA5 reanalysis), hourly, IST | Training weather | CC BY 4.0 |
| Open-Meteo Forecast | Serving weather (fetched by the visitor's browser; server fetch as fallback) | CC BY 4.0 |
| CPCB station RSS feed | Current reading at serving time when reachable | CPCB public feed |
| Open-Meteo Air Quality (CAMS) | Evaluated as a modelled current reading; failed validation in all 9 cities, not used (`reports/tier2_validation.json`) | CC BY 4.0 |

Hours with an observed city AQI, 2018-2023 (of 52,584 per city): Ahmedabad 51,178; Bengaluru
52,421; Chennai 52,327; Delhi 52,456; Hyderabad 52,414; Kolkata 49,659 (68.5% in 2018); Lucknow
52,416; Mumbai 52,157; Pune 49,384. Mean stations behind each city value: Delhi 32.6, Mumbai 14.2,
Bengaluru 8.4, Hyderabad 7.1, Kolkata 5.4, Chennai 5.2, Lucknow 4.0, Ahmedabad 3.3, Pune 3.1.
Full table: `reports/data_coverage.json`.

**Splits (chronological, no shuffling):** forecast origins in 2018-2021 train (1,849,467 rows,
targets not crossing into 2022), 2022 calibrates intervals (465,921 rows), 2023 is the test set
(468,055 rows) and was used only for final reporting.

## Task and features

From an origin at 06, 12, 18 or 20 IST, predict AQI at each of the next 1-36 hours (one direct
model; `horizon` and `origin_hour` are features). Inputs, all knowable at the origin:

- **AQI anchors** (masked together): AQI at origin (readings older than 2 h count as missing),
  6 h and 24 h means (at least 4 and 16 hourly values), 24 h change.
- **Climatology:** city-month-hour mean AQI from 2018-2021 only.
- **Weather at the target hour:** wind speed, direction (sin/cos), mean wind since the origin,
  relative humidity, temperature, dew-point depression, 3 h pressure tendency, 6 h rain sum,
  shortwave radiation, cloud cover.
- **Calendar:** hour, day of week, month, Diwali window (Lakshmi Puja -1 to +3 days), crop-residue
  burning season (Oct-Nov, Delhi and Lucknow), city (categorical).

A leakage test (`tests/unit/test_features.py`) tampers with every AQI value after an origin and
fails if any feature for that origin changes; a second test does the same for weather beyond the
target hour.

## Model

- Three LightGBM quantile regressors (q = 0.1, 0.5, 0.9; 500 rounds, 63 leaves, learning rate 0.05,
  seed 42). They predict the **residual from a baseline**: the current reading if known, otherwise
  climatology. Persistence is therefore the default and weather, calendar and trend inputs adjust
  it. A first version predicting AQI directly lost to persistence with one reading in Pune,
  Hyderabad and Lucknow (`reports/metrics_direct_target.json`); the residual version fixed Lucknow
  and narrowed the gap elsewhere.
- **Anchor scenarios:** in 35% of training origins the anchors are hidden (half: only the level is
  kept; half: none), so one model serves full / single-reading / no-reading situations.
- **Intervals:** conformalised quantile regression (Romano et al., 2019) on 2022, with a separate
  offset for each scenario × horizon band (1-6, 7-12, 13-24, 25-36 h), so any widening is learned
  from data. Offsets in AQI points: full 0.1 / 0.5 / 0.8 / 1.0; single -1.2 / -0.2 / 0.0 / 0.3;
  none 3.6 / 3.9 / 3.8 / 3.4 (negative = raw quantiles were slightly too wide).
- **Baselines:** persistence, climatology, and a random forest (100 trees, trained on a 300k-row
  subsample of the same masked training rows).

## Results on 2023 (held out)

| Situation | MAE | RMSE | R² | RF | Persistence | Seasonal avg | Coverage (target 80%) | Width | Pinball q10 / q50 / q90 |
|---|---|---|---|---|---|---|---|---|---|
| Full | 21.9 | 33.6 | 0.79 | 24.0 | 28.4 | 37.4 | 81.3% | 74 | 4.32 / 10.97 / 5.92 |
| One reading | 23.6 | 35.7 | 0.76 | 27.3 | 28.4 | 37.4 | 81.2% | 80 | 4.52 / 11.82 / 6.39 |
| No reading | 34.0 | 49.9 | 0.53 | 35.0 | – | 37.4 | 79.7% | 107 | 6.35 / 16.98 / 9.23 |

Before conformal calibration, raw quantile coverage was 80.1% (full), 81.5% (one reading) and
75.1% (no reading). Per horizon band, city and category: see the README tables and
`reports/metrics.json`.

**Serving with a late reading.** At serving time the newest reading can be up to ~10 h after the
origin. Re-scoring 2023 with the anchor 2, 4, 6, 8 or 10 h late gave coverage 80.4%, 79.8%,
80.6%, 80.8% and 80.8%, and MAE 25.1-26.2.

**Decision value.** Choosing tomorrow's 1-hour slot from the 18:00 forecast avoided 11.7% of
PM2.5-equivalent exposure vs a random slot (95% CI 11.1-12.4%), 12.0% vs a fixed 7 AM habit and
5.8% vs a fixed 6 PM habit, capturing 54%, 54% and 35% of what perfect hindsight would avoid.

## AQI computed from pollutant readings (validation, not used by the model)

Live sources such as CPCB's station feeds give pollutant concentrations, and newer years (2024-2025)
exist only as concentrations, so we tested whether CPCB's AQI can be reproduced from them.
`scripts/validate_computed_aqi.py` applies the National AQI rules (`vayuwise/aqi.py`: 24-hour means,
8-hour CO and O3, at least 3 pollutants including PM2.5 or PM10) to the 2023 15-minute station data
(Vonter/india-cpcb-aqi releases), averages stations per city and compares with the official hourly
AQI. Best variant (timestamps as IST, latest 8-hour CO/O3 mean): **MAE 20.5 AQI points,
correlation 0.898** over 78,044 city-hours (`reports/computed_aqi_validation.json`).

| City | Hours | MAE | Bias | r |
|---|---|---|---|---|
| Hyderabad | 8,723 | 10.0 | -1.0 | 0.811 |
| Bengaluru | 8,723 | 12.2 | +0.1 | 0.778 |
| Mumbai | 8,726 | 16.2 | -3.7 | 0.925 |
| Chennai | 8,706 | 16.3 | -2.1 | 0.706 |
| Kolkata | 8,723 | 20.0 | -0.4 | 0.901 |
| Ahmedabad | 8,722 | 21.8 | +2.6 | 0.742 |
| Pune | 8,275 | 21.9 | -0.6 | 0.714 |
| Lucknow | 8,723 | 27.5 | -0.5 | 0.834 |
| Delhi | 8,723 | 38.4 | +3.5 | 0.887 |

The difference is close to the forecast's own error, because CPCB applies data validation that the
raw readings do not show. So computed AQI is **not** used as a training target (no retraining on
2024-2025) or as the model's current-reading input; if shown, it must be labelled "approximate AQI
computed from observed CPCB pollutant readings".

## Known failure modes and limitations

- **Distribution shift:** 2023 differs from 2018-2021 (e.g. Lucknow's no-reading error, MAE 69.3,
  is close to its seasonal-average error, 71.8). Monitoring networks and emissions keep changing.
- **Station-mix changes:** the city value is a mean over whichever stations reported; new or
  missing stations change it without any change in air.
- **Mean over stations:** one city number hides large within-city differences.
- **City-level only:** not a forecast for a street, school or home.
- **Reanalysis vs forecast weather:** trained on ERA5, served on forecasts ("perfect
  prognosis"); forecast weather errors are not reflected in the 2023 metrics.
- **Extremes:** Severe hours are rare in training; the band held 60.6% of the time.
- **Without a reading** in Pune and Lucknow, coverage was under 70%; the app refuses to show a
  no-reading forecast there and asks for a reading. In Pune and Hyderabad the no-reading forecast
  is no better than the seasonal average.
- **Persistence** is as good or better with one reading in Pune and Hyderabad.
- **Diwali dates** for 2019 and 2020 could not be confirmed from a primary source.
- **Explanations** (SHAP on the median model, optional LIME) describe how the model used its
  inputs, not physical causes; SHAP/LIME differences are not a measure of uncertainty.

## Ethics and safety

No accounts, no tracking, no user data stored; a user-entered reading is used only for that
request. The app never presents a typical value as the current AQI, labels every value's source,
and shows "Not medical advice" on every page.

## Reproduce

`make data && make train && make backtest` (fixed seeds, pinned `requirements.txt`, about 8 minutes
of training on a laptop CPU).
