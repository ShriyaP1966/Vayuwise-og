// UI strings from web/locales/<lang>.json. Missing keys fall back to English, then the key.
// Numbers and dates use the selected language with Latin digits everywhere (charts included).

const cache = {};
let current = "en";
const LOCALES = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };

async function load(lang) {
  if (!cache[lang]) {
    const res = await fetch(`locales/${lang}.json?v=3`);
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

const locale = () => `${LOCALES[current]}-u-nu-latn`;

export function fmtNum(n, digits = 0) {
  return new Intl.NumberFormat(locale(), { maximumFractionDigits: digits, minimumFractionDigits: 0 }).format(n);
}

export function fmtPct(fraction, digits = 0) {
  return new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: digits }).format(fraction);
}

export function fmtTime(iso) {
  return new Date(iso).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
}

export function fmtDay(iso) {
  return new Date(iso).toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "short" });
}

export function fmtDateTime(iso) { return `${fmtDay(iso)}, ${fmtTime(iso)}`; }

export function cityName(key) { return t(`cityname.${key}`, key); }

export function speechLang() { return LOCALES[current]; }
