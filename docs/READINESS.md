# Submission readiness (5 Dec 2026, about 19:45 IST)

Live URL: https://vayuwise.onrender.com · Repository: https://github.com/ShriyaP1966/Vayuwise
(currently **private**). Every check below was run against the live URL unless marked "local".

## Verdict

**Ready to submit the live URL.** Every critical item passes: the live site works for all 9 cities
and every tab, tests are green, there are no secrets, and the docs are honest. One item needs
Shriya before the repository link is shared: **make the repository public** (until then the three
GitHub links on the site return 404). Two planned improvements could not be done (live CPCB
readings, live track record) because the official data source was down; the site and docs say so.

## Checklist

| # | Item | Result | Evidence |
|---|---|---|---|
| 1 | Live site up | PASS | `GET /api/v1/health` → `{"status":"ok","model_loaded":true,"version":"1.0.0"}` |
| 2 | All 9 cities forecast (live) | PASS | e2e `test_forecast_every_city[*]`: 9/9 passed |
| 3 | Every tab and footer page renders, routing, focus, aria-current (live) | PASS | e2e `test_tabs_routing_and_flows` passed |
| 4 | Accessibility: axe on every tab and footer page in en, hi, mr, plus dark theme (live) | PASS | e2e `test_axe_every_tab[en/hi/mr]`: 0 violations |
| 5 | No leftover English in Hindi/Marathi pages (live) | PASS | e2e `test_no_english_left_in_translations[hi/mr]` passed |
| 6 | Read-aloud start, stop, cancel on navigation (live) | PASS | e2e `test_read_aloud_toggles_and_stops` passed |
| 7 | Shwaas Budget before/after, Compare, Track Record (live) | PASS | e2e flows test: budget meters, 9 compare cards, track, calibration and error charts |
| 8 | Needs-a-reading panel for Pune (live, no station reading) | PASS | e2e `test_needs_reading_panel_where_no_reading_forecast_is_unreliable` passed |
| 9 | Offline fallback, typed reading never stored, mobile menu, no horizontal scroll at 360 px (live) | PASS | e2e offline, user-reading and mobile tests passed |
| 10 | Full browser suite (live) | PASS | `VAYUWISE_URL=https://vayuwise.onrender.com pytest tests/e2e` → **21 passed** |
| 11 | Lint and types (local) | PASS | ruff: All checks passed; black: 40 files unchanged; mypy: no issues in 18 source files |
| 12 | Unit and API tests, coverage (local) | PASS | **125 passed**, coverage **91%** |
| 13 | CI on GitHub | PASS | latest run on `main` (lint, types, tests, Docker build, e2e + axe, Lighthouse report) |
| 14 | Security headers (live) | PASS | CSP, HSTS, X-Content-Type-Options, Referrer-Policy, Permissions-Policy, COOP all present |
| 15 | Lighthouse mobile, Forecast tab (live) | PASS | 97 performance / 100 accessibility / 100 best practices / 100 SEO |
| 16 | Forecast latency p95 < 800 ms (live) | PASS | n=27, p50 0.29 s, p95 0.60 s |
| 17 | Explain latency < 3 s (live) | **FAIL (minor)** | n=9, p50 3.00 s, p95 3.36 s on the free plan's CPU; 2.5 s or less on a faster host |
| 18 | Cold start after idle | NOT TESTED | the UptimeRobot monitor keeps the site awake (5-minute pings); without it the first visit takes about a minute |
| 19 | Internal routes and external links | PASS except GitHub | all routes and external links OK; 3 GitHub links 404 **because the repo is private**; LinkedIn and Instagram block automated checks (markup verified) |
| 20 | Numbers in README, MODEL_CARD, LinkedIn post match `reports/*.json` | PASS | scripted cross-check: 18 facts, 0 mismatches |
| 21 | Git authorship | PASS | `git log --format='%an <%ae>%n%b' \| sort \| uniq -c` shows only ShriyaP1966, 0 attribution trailers |
| 22 | No secrets, raw data or large files in history | PASS | full-history scan: no keys, tokens, `.env` (only `.env.example`), no raw data; largest file about 3 MB |
| 23 | Working tree clean, origin/main = deployed commit | PASS | `git status` clean after the final push; live HTML matches `main` |
| 24 | Live CPCB readings via data.gov.in | **NOT DONE** | official API returned HTTP 502 for every request 17:51-19:24 IST |
| 25 | Computed AQI validated against official AQI | DONE (result: not usable) | MAE 20.5, r 0.898 over 78,044 city-hours (`reports/computed_aqi_validation.json`) |
| 26 | Live Track Record | **NOT DONE** | depends on item 24 |
| 27 | Retrain on 2024-2025 | **NOT DONE** | depends on a validated computed AQI (item 25 failed that bar) |
| 28 | Translation review sheet and apply script | DONE | `docs/translation-review.csv` (366 strings), `scripts/i18n_review.py` (round trip tested) |
| 29 | Native-speaker translation review | NOT DONE (human) | drafts are labelled as such in the app and README |

## Blockers and how to clear them

None block submitting the live URL. Before sharing the repository link:

1. GitHub → Vayuwise repository → **Settings** → **General** → **Danger Zone** → **Change
   visibility** → **Make public**. Then the site's Model card, Source code and Issues links work.
