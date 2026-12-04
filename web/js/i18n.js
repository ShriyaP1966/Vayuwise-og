// UI strings from web/locales/<lang>.json. Missing keys fall back to English, then the key.

const cache = {};
let current = "en";

async function load(lang) {
  if (!cache[lang]) {
    const res = await fetch(`locales/${lang}.json`);
    cache[lang] = res.ok ? await res.json() : {};
  }
  return cache[lang];
}

export async function setLang(lang) {
  await load("en");
  await load(lang);
  current = lang;
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const value = t(el.dataset.i18n, null);
    if (value !== null) el.textContent = value;
  });
}

export function lang() { return current; }

export function t(key, fallback = undefined, vars = {}) {
  let s = cache[current]?.[key] ?? cache.en?.[key];
  if (s === undefined) return fallback === undefined ? key : fallback;
  for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, v);
  return s;
}

const LOCALES = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };

export function fmtTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString(LOCALES[current], { hour: "numeric", minute: "2-digit" });
}

export function fmtDay(iso) {
  const d = new Date(iso);
  return d.toLocaleDateString(LOCALES[current], { weekday: "short", day: "numeric", month: "short" });
}

export function speechLang() { return LOCALES[current]; }
