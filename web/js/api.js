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
    safeStorage((s) => s.setItem(SAVED_KEY + body.city, JSON.stringify({ savedAt: Date.now(), data })));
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
