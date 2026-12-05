# LinkedIn post (draft)

Every number below comes from `reports/metrics.json` and `reports/backtest.json` (2023 data the
model never saw while training).

---

One AQI number tells you how bad the air is. It doesn't tell you when it will be better.

So I built **Vayuwise** for PromptWars x UDTech India 2026 @UDTech India: an hourly air quality
forecast for 9 Indian cities that also says how sure it is, why it expects what it does, and when
to step out.

What it does:
🌫️ Forecasts AQI for each of the next 36 hours, with an 80% range instead of a single guess
🕐 Clear Hour: picks the cleanest window for your walk or run
🔍 Why: shows how wind, season, time of day and the current reading moved the forecast
🫁 Shwaas Budget (श्वास, breath): adds up how much polluted air your day's plan makes you breathe, and suggests better times
📊 Track Record: forecast vs reality for every day of 2023, including where it fails

Tested on 2023, a year the model never saw:
• With one current reading, typical error was 23.6 AQI points (simply repeating the reading: 28.4)
• The 80% range held 81.2% of the time
• Picking tomorrow's Clear Hour from the forecast avoided 11.7% of exposure compared with a random hour (95% CI 11.1-12.4%)

What it doesn't do yet, honestly:
• Live station readings can't reach my free host, so for the best forecast you type in a current AQI from CPCB or any app
• Forecasts are city-level, not for your street
• On Severe-pollution hours the range held only 60.6% of the time
• Hindi and Marathi are drafts awaiting native-speaker review

Try it: https://vayuwise.onrender.com
Code: https://github.com/ShriyaP1966/Vayuwise (add this line only once the repository is public)

Not medical advice. Built with CPCB data via Vonter/india-cpcb-aqi (ODbL) and weather from Open-Meteo.

#PromptWars #UDTech #AirQuality #MachineLearning #ExplainableAI #India #OpenData

---

**Tagging UDTech India:** when you paste this into LinkedIn, type "@UDTech India" and pick the
company from the dropdown so it links to https://www.linkedin.com/company/udtech-india/.

## Screenshots to attach

1. `docs/screenshots/forecast-desktop.png`. Alt text: "Vayuwise forecast for Delhi: a 36-hour line
   with a shaded 80% range over coloured AQI category bands, with the Clear Hour highlighted."
2. `docs/screenshots/budget.png`. Alt text: "Shwaas Budget result: two bars comparing the planned
   day with a suggested time for a run, as a percentage of a clean-air budget."
3. `docs/screenshots/track.png`. Alt text: "Track Record: forecast vs observed AQI for one 2023 day,
   with charts showing how often the 80% range held at each lead time."
