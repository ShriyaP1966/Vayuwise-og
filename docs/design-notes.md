# Design notes

How the reference apps informed Vayuwise's layout and what we deliberately do differently.

**Method and its limits.** On 5 Dec 2026 we reviewed the True AQI App Store listing and IQAir's
Delhi city page as text (page content fetched and read, not hands-on use of the apps). SAFAR-Air,
Skymet AQI and Breathe Easy are described from their public descriptions only. Nothing below is a
claim about features we could not observe, and no assets or layouts were copied.

## What we observed

| App | What it shows | What it does not show (in what we reviewed) |
|---|---|---|
| **True AQI** (iOS) | Live CPCB station AQI on India's National AQI scale, last-report time per station, nearest station, a 24-hour chart of live vs official 24-hour average, per-pollutant charts, a "vibe check" (exercise, masks, windows, travel), share card | No forecast, no uncertainty, no track record, no personal planning |
| **IQAir AirVisual** (Delhi page) | Station count and contributors (CPCB, DPCC, US Embassy), locality rankings, US AQI by default | In the text we read: no headline city forecast, no reasons, no uncertainty, no accuracy record |
| **SAFAR-Air** (IITM Pune / MoES) | 1-3 day metro forecasts with advisories (public description) | Not reviewed hands-on |
| **Skymet AQI** | Mask, ventilation and exercise advisories (public description) | Not reviewed hands-on |
| **Breathe Easy AQI Forecaster** | Hourly forecasts up to about 36 h, US-focused (public description) | Not India-specific |

## Patterns we borrowed

- **Source and time on every reading** (True AQI shows last-report time per station). Vayuwise's
  data-source chip names the tier (observed / your reading / none), the station, distance from the
  city centre and minutes since the reading.
- **India's National AQI scale, not US AQI** (IQAir defaults to US AQI; True AQI uses CPCB's).
- **A shareable card** for one's day, generated client-side.
- **Activity-centred advice** (True AQI's vibe check, Skymet's advisories), but rule-based from
  CPCB's own category health statements and split by profile.

## What we do differently

1. **How sure:** every hour has a calibrated 80% prediction interval, and the app says how often
   that band held in 2023 for the same situation and city. Where it did not hold well enough
   (under 70% coverage) the app declines to show a forecast and asks for a reading.
2. **Why:** a Why panel shows how groups of inputs moved the model's forecast (SHAP), in AQI points,
   with an optional second method (LIME), and words that describe the model, not physical causes.
3. **Track record:** forecast vs observed for any 2023 day and city, errors by horizon, city and
   pollution range, and an automatically generated "where it struggles" list.
4. **Plan, not just a number:** Clear Hour picks the lowest-exposure window for an activity;
   Saans Budget turns a day's plan into a breathing dose and suggests better start times.

## Visual direction

Calm field-notes look: paper background, moss primary, clay accent, sky for uncertainty bands,
muted CPCB category colours that always come with a text label and a distinct shape. Humanist
serif headings (Fraunces), Inter for text, Noto Sans Devanagari for Hindi and Marathi, all
self-hosted. One primary action per card, 44 px touch targets, light and dark themes.
