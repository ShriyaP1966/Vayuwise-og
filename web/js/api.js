// Thin API client with an offline fallback for the last successful forecast.

const SAVED_KEY = "vayuwise:last-forecast:";

function safeStorage(fn) {
  try { return fn(window.localStorage); } catch { return null; }
}

async function request(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try { detail = (await res.json()).detail || detail; } catch { /* keep default */ }
    if (Array.isArray(detail)) detail = detail.map((d) => d.msg).join("; ");
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export const getCities = () => request("/api/v1/cities");

export async function getForecast(body) {
  try {
    const data = await request("/api/v1/forecast", { method: "POST", body: JSON.stringify(body) });
    // Offline copy only for forecasts without a typed reading: a reading is never stored.
    if (body.current_aqi == null) {
      safeStorage((s) => s.setItem(SAVED_KEY + body.city, JSON.stringify({ savedAt: Date.now(), data })));
    }
    return { data, saved: null };
  } catch (err) {
    const saved = safeStorage((s) => JSON.parse(s.getItem(SAVED_KEY + body.city) || "null"));
    if (saved && (err.status === undefined || err.status >= 500)) return { data: saved.data, saved: saved.savedAt };
    throw err;
  }
}

export const explain = (body) => request("/api/v1/explain", { method: "POST", body: JSON.stringify(body) });
export const plan = (body) => request("/api/v1/plan", { method: "POST", body: JSON.stringify(body) });
export const trackRecord = (city, date) =>
  request(`/api/v1/track-record?city=${encodeURIComponent(city)}&date=${encodeURIComponent(date)}`);

// Weather is fetched from Open-Meteo by the browser (only the city's coordinates are sent), so
// every visitor uses their own free quota. The server validates it and falls back to its own
// fetch if this returns null.
const WEATHER_VARS = [
  "temperature_2m", "relative_humidity_2m", "dew_point_2m", "precipitation", "surface_pressure",
  "cloud_cover", "wind_speed_10m", "wind_direction_10m", "shortwave_radiation",
];
const weatherCache = {};

export async function getWeather(city) {
  if (!city) return null;
  const hit = weatherCache[city.key];
  if (hit && Date.now() - hit.at < 30 * 60e3) return hit.data;
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.search = new URLSearchParams({
    latitude: city.lat, longitude: city.lon, hourly: WEATHER_VARS.join(","),
    timezone: "Asia/Kolkata", past_days: 1, forecast_days: 3,
  }).toString();
  try {
    const res = await fetch(url, { referrerPolicy: "no-referrer" });
    if (!res.ok) return null;
    const json = await res.json();
    const data = { time: json.hourly.time };
    for (const v of WEATHER_VARS) data[v] = json.hourly[v];
    weatherCache[city.key] = { at: Date.now(), data };
    return data;
  } catch {
    return null;
  }
}

export const compare = (body) => request("/api/v1/compare", { method: "POST", body: JSON.stringify(body) });
export const modelInfo = () => request("/api/v1/model");

/** Weather for several cities in ONE Open-Meteo request (it accepts comma-separated coordinates). */
export async function getWeatherMany(cities) {
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.search = new URLSearchParams({
    latitude: cities.map((c) => c.lat).join(","), longitude: cities.map((c) => c.lon).join(","),
    hourly: WEATHER_VARS.join(","), timezone: "Asia/Kolkata", past_days: 1, forecast_days: 3,
  }).toString();
  try {
    const res = await fetch(url, { referrerPolicy: "no-referrer" });
    if (!res.ok) return {};
    const json = await res.json();
    const list = Array.isArray(json) ? json : [json];
    const out = {};
    list.forEach((item, i) => {
      const data = { time: item.hourly.time };
      for (const v of WEATHER_VARS) data[v] = item.hourly[v];
      out[cities[i].key] = data;
      weatherCache[cities[i].key] = { at: Date.now(), data };
    });
    return out;
  } catch {
    return {};
  }
}
