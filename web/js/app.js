// Vayuwise front end: hash-routed tabs, plain ES modules, no framework.

import * as api from "./api.js?v=5";
import { barChart, categoryBadge, categoryOf, CATEGORIES, chartLegend, driverStrip, forecastChart, legendHTML, spark, trackChart } from "./chart.js?v=5";
import { cityName, fmtDateTime, fmtDay, fmtNum, fmtPct, fmtTime, lang, setLang, speechLang, t } from "./i18n.js?v=5";
import { downloadIcs, shareCard } from "./share.js?v=5";
import { onSpeechChange, speechState, speechSupported, startSpeech, stopSpeech, togglePause } from "./speech.js?v=5";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];
const ROUTES = ["home", "forecast", "why", "budget", "compare", "track", "health", "about", "faq", "help", "privacy", "terms"];
const ACTIVITIES = ["walk", "brisk_walk", "jog", "run", "cycling", "commute", "desk", "sleep"];
// The reading lives only in memory and the URL: it is never written to storage.
const state = { route: "home", city: "delhi", cities: [], reading: null, forecast: null, forecastKey: "", plan: null, model: null, track: null };

function store(key, value) {
  try {
    if (value === undefined) return window.localStorage.getItem(key);
    window.localStorage.setItem(key, value);
  } catch { /* storage unavailable: preferences just won't persist */ }
  return null;
}

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const status = (msg) => { $("#status").textContent = msg || ""; };
const listFmt = (items) => new Intl.ListFormat(`${speechLang()}-u-nu-latn`, { type: "conjunction" }).format(items);
const weather = () => api.getWeather(state.cities.find((c) => c.key === state.city));

function applyStyles(root) {
  root.querySelectorAll("[data-style]").forEach((n) => {
    for (const part of n.dataset.style.split(";")) { const [k, v] = part.split(":"); if (k) n.style.setProperty(k, v); }
  });
}

function activityOptions(select, selected) {
  select.replaceChildren(...ACTIVITIES.map((a) => {
    const o = document.createElement("option");
    o.value = a; o.textContent = t("activity." + a); o.selected = a === selected;
    return o;
  }));
}

function errorText(err) {
  const m = String(err.message || "");
  if (m.includes("outside the hours")) return t("budget.err.outside");
  if (m.includes("does not cover")) return t("budget.err.nocover");
  if (m.includes("temporarily unavailable")) return t("err.weather");
  return t("err.generic");
}

/* ---------- Routing ---------- */
function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  const params = new URLSearchParams(query);
  return { route: ROUTES.includes(path || "home") ? (path || "home") : "notfound", params };
}

function hashFor(route) {
  const p = new URLSearchParams({ city: state.city });
  if (state.reading) p.set("aqi", state.reading);
  return `#/${route === "home" ? "" : route}?${p}`;
}

function syncUrl() { history.replaceState(null, "", hashFor(state.route)); }

function showPage(name) {
  $$(".page").forEach((p) => { p.hidden = p.dataset.page !== name; });
}

async function route() {
  const { route: name, params } = parseHash();
  const city = params.get("city");
  if (city && state.cities.some((c) => c.key === city) && city !== state.city) { state.city = city; $("#city").value = city; }
  if (params.has("aqi")) {  // a link without ?aqi= keeps the reading already in memory
    const aqi = Number(params.get("aqi"));
    state.reading = aqi >= 1 && aqi <= 500 ? Math.round(aqi) : null;
  }
  stopSpeech();
  state.route = name;
  showPage(name);
  $$(".tabs a").forEach((a) => {
    if (a.dataset.route === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  closeMenu();
  syncUrl();
  const page = $(`.page[data-page="${name}"]`);
  const h1 = page?.querySelector(".page-h1");
  document.title = `${h1 ? h1.textContent.trim() : "Vayuwise"} · Vayuwise`;
  if (name !== "home" || document.activeElement !== document.body) h1?.focus({ preventScroll: true });
  window.scrollTo(0, 0);
  await loaders[name]?.();
}

/* ---------- Header ---------- */
function applyTheme(theme) {
  const root = document.documentElement;
  if (theme) root.dataset.theme = theme; else delete root.dataset.theme;
  const dark = theme ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  $("#theme").setAttribute("aria-pressed", String(dark));
  $("#theme-value").textContent = t(dark ? "theme.dark" : "theme.light");
}

function closeMenu() { $("#site-menu").classList.remove("open"); $("#menu-toggle").setAttribute("aria-expanded", "false"); }

function setCityNames() { $$(".city-name").forEach((n) => { n.textContent = cityName(state.city); }); }

/* ---------- Forecast data ---------- */
async function ensureForecast(force = false) {
  const key = `${state.city}|${state.reading}|${lang()}|${$("#clear-activity").value}|${$("#clear-duration").value}`;
  if (!force && state.forecast && state.forecastKey === key) return state.forecast;
  status(t("status.loading"));
  try {
    const { data, saved } = await api.getForecast({
      city: state.city, current_aqi: state.reading, lang: lang(), weather: await weather(),
      activity: $("#clear-activity").value || "walk", duration_minutes: Number($("#clear-duration").value || 60),
    });
    state.forecast = data; state.forecastKey = key;
    status(saved ? t("status.saved", "", { time: fmtTime(new Date(saved).toISOString()) }) : "");
    return data;
  } catch (err) {
    status(`${t("status.error")} ${errorText(err)}`);
    return null;
  }
}

function forecastSummary(f) {
  const h = f.hours;
  const peak = h.reduce((m, x) => (x.p50 > m.p50 ? x : m), h[0]);
  const low = h.reduce((m, x) => (x.p50 < m.p50 ? x : m), h[0]);
  return t("forecast.summary", "", {
    city: cityName(f.city), first: fmtNum(h[0].p50), firstCat: t("cat." + h[0].category),
    peak: fmtNum(peak.p50), peakTime: fmtDateTime(peak.time), low: fmtNum(low.p50), lowTime: fmtDateTime(low.time),
  });
}

function anchorText(a) {
  if (a.tier === "observed") {
    return t("anchor.observed", "", { value: fmtNum(a.value), n: fmtNum(a.n_stations), station: a.station, km: fmtNum(a.station_distance_km, 1), time: fmtTime(a.observed_at), mins: fmtNum(a.freshness_minutes) });
  }
  return a.tier === "user" ? t("anchor.user", "", { value: fmtNum(a.value) }) : t("anchor.none");
}

function reliabilityText(r, city) {
  if (!r.validated) return t("rel.unvalidated", "", { city: cityName(city), cov: fmtPct(r.coverage_city) });
  return t("rel.note", "", { cov: fmtPct(r.coverage_2023), city: fmtPct(r.coverage_city) });
}

/* ---------- Pages ---------- */
async function loadHome() {
  $("#preview-city").textContent = cityName(state.city);
  $("#cat-list").innerHTML = CATEGORIES.map((c) => `<li class="card cat-card cat-edge-${c.key}"><p class="cat-head">${categoryBadge(c.key)}<span class="cat-range">${fmtNum(c.lo)}-${fmtNum(c.hi)}</span></p><p>${esc(t("catmean." + c.key))}</p></li>`).join("");
  const info = await modelInfo();
  if (info) $("#trust-coverage").textContent = t("home.trust2n", "", { cov: fmtPct(info.test_summary.single.coverage, 1) });
  const f = await ensureForecast();
  if (!f) return;
  const chip = $("#preview-chip");
  chip.dataset.tier = f.anchor.tier; chip.textContent = t("tier." + f.anchor.tier);
  if (!f.reliability.validated) { $("#preview-chart").replaceChildren(); $("#preview-summary").textContent = reliabilityText(f.reliability, f.city); return; }
  forecastChart($("#preview-chart"), f.hours, f.clear_hour?.best, forecastSummary(f), { w: 640, h: 260 });
  const c = f.clear_hour;
  $("#preview-summary").textContent = forecastSummary(f) + (c ? " " + t("home.previewClear", "", { start: fmtDateTime(c.best.start) }) : "");
}

async function modelInfo() {
  if (!state.model) state.model = await api.modelInfo().catch(() => null);
  return state.model;
}

async function loadForecast(force = false) {
  const f = await ensureForecast(force);
  if (!f) return;
  const a = f.anchor;
  const chip = $("#source-chip");
  chip.dataset.tier = a.tier; chip.textContent = t("tier." + a.tier);
  $("#anchor-detail").textContent = anchorText(a);
  $("#unusual-note").hidden = !a.unusual;
  $("#unusual-note").textContent = a.unusual ? t("anchor.unusual", "", { city: cityName(f.city) }) : "";
  $("#chart-legend").innerHTML = chartLegend(["now", "clear", "median", "band"]);
  $("#legend").innerHTML = legendHTML();
  $("#reliability").textContent = reliabilityText(f.reliability, f.city);
  const gen = new Date(f.generated_at);
  $("#updated").textContent = t("forecast.updated", "", { time: fmtTime(f.generated_at), origin: fmtDateTime(f.origin) });
  void gen;
  renderAdvice();
  const needs = !f.reliability.validated;
  $("#needs-reading").hidden = !needs;
  $("#forecast-chart").closest("figure").hidden = needs;
  if (needs) {
    $("#needs-title").textContent = t("needs.title", "", { city: cityName(f.city) });
    $("#needs-why").textContent = t("needs.why", "", { city: cityName(f.city), cov: fmtPct(f.reliability.coverage_city) });
    $("#forecast-chart").replaceChildren(); $("#forecast-chart").setAttribute("aria-busy", "false");
    $("#forecast-summary").textContent = reliabilityText(f.reliability, f.city);
    $("#clear-result").textContent = ""; $("#stats").innerHTML = ""; $("#forecast-table-wrap").replaceChildren();
    return;
  }
  const summary = forecastSummary(f);
  forecastChart($("#forecast-chart"), f.hours, f.clear_hour?.best, summary);
  $("#forecast-summary").textContent = summary;
  const h = f.hours;
  const peak = h.reduce((m, x) => (x.p50 > m.p50 ? x : m), h[0]);
  const low = h.reduce((m, x) => (x.p50 < m.p50 ? x : m), h[0]);
  $("#stats").innerHTML = [
    [h[0].p50, t("stats.next", "", { time: fmtTime(h[0].time) })],
    [peak.p50, t("stats.peak", "", { time: fmtDateTime(peak.time) })],
    [low.p50, t("stats.low", "", { time: fmtDateTime(low.time) })],
  ].map(([v, l]) => `<div class="stat"><strong>${fmtNum(v)}</strong><span>${esc(l)}</span></div>`).join("");
  if (!$("#forecast-table-wrap").hidden) renderTable(f);  // built on demand when opened
  renderClear(f);
}

function renderTable(f) {
  const rows = f.hours.map((h) => `<tr><th scope="row">${esc(fmtDateTime(h.time))}</th><td class="num">${fmtNum(h.p50)}</td><td class="num">${fmtNum(h.p10)}-${fmtNum(h.p90)}</td><td>${categoryBadge(h.category)}</td></tr>`).join("");
  $("#forecast-table-wrap").innerHTML = `<table><caption>${esc(t("table.caption", "", { city: cityName(f.city) }))}</caption>
    <thead><tr><th scope="col">${esc(t("table.time"))}</th><th scope="col" class="num">${esc(t("table.median"))}</th><th scope="col" class="num">${esc(t("table.band"))}</th><th scope="col">${esc(t("table.category"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderClear(f) {
  const c = f.clear_hour;
  const box = $("#clear-result");
  if (!c) { box.textContent = t("clear.none"); return; }
  box.innerHTML = `<p><strong>${esc(fmtDay(c.best.start))}, ${esc(fmtTime(c.best.start))} - ${esc(fmtTime(c.best.end))}</strong><br>${categoryBadge(categoryOf(c.best.mean_aqi).key)}
    <span class="muted">${esc(t("clear.aqiRange", "", { aqi: fmtNum(c.best.mean_aqi), lo: fmtNum(c.best.mean_low), hi: fmtNum(c.best.mean_high) }))}</span></p>
    <p class="small">${esc(t("clear.better", "", { pct: fmtNum(c.exposure_saving_pct), worst: `${fmtTime(c.worst.start)} - ${fmtTime(c.worst.end)}` }))}</p>
    <p class="small muted">${esc(t("clear.band." + c.band))} ${esc(t("clear.note", "", { width: fmtNum(c.width), band: c.horizon_band, cov: fmtPct(f.reliability.coverage_by_band[c.horizon_band]) }))}</p>`;
}

function renderAdvice() {
  const f = state.forecast;
  if (!f) return;
  const p = $("#advice-profile").value;
  const html = `<p>${categoryBadge(f.advice.category)} <span class="muted">${esc(t("advice.next"))}</span></p><p><strong>${esc(f.advice[p])}</strong></p>
    <p class="small"><span class="muted">${esc(t("advice.cpcb"))}</span> ${esc(f.advice.cpcb_health_statement)}</p>`;
  $("#advice-result").innerHTML = html;
  $("#advice-short").innerHTML = `<p>${categoryBadge(f.advice.category)}</p><p>${esc(f.advice.runner)}</p>`;
}

/* ---------- Why ---------- */
async function loadWhy() {
  const f = await ensureForecast();
  howNumbers();
  if (!f) return;
  if (!f.reliability.validated) { $("#why-result").textContent = reliabilityText(f.reliability, f.city); $("#why-strip").replaceChildren(); return; }
  const sel = $("#why-hour");
  const prev = sel.value;
  sel.replaceChildren(...f.hours.map((h) => {
    const o = document.createElement("option");
    o.value = h.time; o.textContent = `${fmtDateTime(h.time)} (~${fmtNum(h.p50)})`;
    return o;
  }));
  sel.value = f.hours.some((h) => h.time === prev) ? prev : f.clear_hour?.best.start || f.hours[0].time;
  await explainHour();
}

async function explainHour() {
  const box = $("#why-result");
  box.setAttribute("aria-busy", "true");
  try {
    const e = await api.explain({ city: state.city, hour: $("#why-hour").value, current_aqi: state.reading, lang: lang(), lime: $("#why-lime").checked, weather: await weather() });
    const max = Math.max(5, ...e.drivers.map((d) => Math.abs(d.points)));
    const bars = (list) => `<ul class="drivers">${list.map((d) => {
      const w = (Math.abs(d.points) / max) * 50;
      const pos = d.points >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%`;
      return `<li class="driver"><strong>${esc(d.name)}</strong><div class="bar" role="img" aria-label="${esc(d.sentence)}"><span class="${d.points >= 0 ? "up" : "down"}" data-style="${pos}"></span></div><p>${esc(d.sentence)}</p></li>`;
    }).join("")}</ul>`;
    box.innerHTML = `<p>${esc(e.base_sentence)}</p><p><strong>${esc(t("why.result", "", { value: fmtNum(e.prediction) }))}</strong></p>${bars(e.drivers)}
      ${e.lime ? `<h3>${esc(t("why.limeTitle"))}</h3>${bars(e.lime)}` : ""}<p class="small muted">${esc(t("why.note"))}</p>`;
    applyStyles(box);
    driverStrip($("#why-strip"), e.strip, Object.fromEntries(e.drivers.map((d) => [d.key, d.name])));
  } catch (err) {
    box.textContent = `${t("status.error")} ${errorText(err)}`;
  } finally {
    box.setAttribute("aria-busy", "false");
  }
}

async function howNumbers() {
  const info = await modelInfo();
  if (!info) return;
  const s = info.test_summary;
  const text = t("how.numbers", "", { mae1: fmtNum(s.single.mae, 1), cov1: fmtPct(s.single.coverage, 1), mae0: fmtNum(s.none.mae, 1), cov0: fmtPct(s.none.coverage, 1) });
  $("#how-numbers").textContent = text;
  $("#about-numbers").textContent = text;
  $("#faq-a3").textContent = t("faq.a3n", "", { mae: fmtNum(s.single.mae, 1), cov: fmtPct(s.single.coverage, 1) });
}

/* ---------- Shwaas Budget ---------- */
function activityRow(item) {
  const li = document.createElement("li");
  li.className = "activity";
  const id = Math.random().toString(36).slice(2, 8);
  li.innerHTML = `
    <label for="a-${id}">${esc(t("budget.activity"))}<select id="a-${id}" name="activity"></select></label>
    <label for="s-${id}">${esc(t("budget.start"))}<input id="s-${id}" type="time" name="start" value="${item.start}" required></label>
    <label for="m-${id}">${esc(t("budget.minutes"))}<input id="m-${id}" type="number" name="minutes" min="10" max="600" step="5" value="${item.minutes}" required></label>
    <label class="check"><input type="checkbox" name="movable" ${item.movable ? "checked" : ""}> ${esc(t("budget.movable"))}</label>
    <label for="e-${id}">${esc(t("budget.earliest"))}<input id="e-${id}" type="time" name="earliest" value="${item.earliest || "05:00"}"></label>
    <label for="l-${id}">${esc(t("budget.latest"))}<input id="l-${id}" type="time" name="latest" value="${item.latest || "21:00"}"></label>
    <button type="button" class="btn btn-quiet remove">${esc(t("budget.remove"))}</button>`;
  activityOptions(li.querySelector("select"), item.activity);
  li.querySelector(".remove").addEventListener("click", () => { li.remove(); updateAdd(); });
  return li;
}

function fillSamplePlan() {
  const list = $("#activities");
  if (list.children.length) return;
  list.append(
    activityRow({ activity: "run", start: "18:00", minutes: 45, movable: true, earliest: "05:00", latest: "21:00" }),
    activityRow({ activity: "commute", start: "09:00", minutes: 60, movable: false }),
  );
  updateAdd();
}

function relabelActivityRows() {
  const items = readPlan();
  $("#activities").replaceChildren(...items.map((i) => activityRow({ ...i, earliest: i.earliest || "05:00", latest: i.latest || "21:00" })));
  updateAdd();
}

function updateAdd() { $("#add-activity").disabled = $("#activities").children.length >= 6; }

function readPlan() {
  return [...$("#activities").children].map((li) => {
    const v = (n) => li.querySelector(`[name="${n}"]`);
    const movable = v("movable").checked;
    return { activity: v("activity").value, start: v("start").value, minutes: Number(v("minutes").value), movable, earliest: movable ? v("earliest").value || null : null, latest: movable ? v("latest").value || null : null };
  });
}

function meter(label, pct, cls) {
  const scaleMax = Math.max(200, pct.high * 1.1);
  const w = (v) => `${Math.min(100, (v / scaleMax) * 100).toFixed(1)}%`;
  return `<div class="meter-row"><span>${esc(label)}</span>
    <div class="meter-track" role="img" aria-label="${esc(t("budget.meterLabel", "", { label, mid: fmtNum(pct.mid), low: fmtNum(pct.low), high: fmtNum(pct.high) }))}">
      <span class="meter-fill ${cls}" data-style="width:${w(pct.mid)}"></span>
      <span class="meter-band" data-style="left:${w(pct.low)};width:${w(pct.high - pct.low)}"></span>
      <span class="meter-ref" data-style="left:${w(100)}"></span>
    </div><strong>${fmtNum(pct.mid)}%</strong></div>`;
}

async function submitPlan(ev) {
  ev?.preventDefault();
  const box = $("#budget-result");
  const btn = $("#budget-form button[type=submit]");
  btn.disabled = true;
  try {
    const day = $("#budget-form").querySelector("input[name=day]:checked").value;
    const p = await api.plan({ city: state.city, day, activities: readPlan(), current_aqi: state.reading, profile: $("#budget-profile").value, lang: lang(), weather: await weather() });
    state.plan = p;
    const when = (iso) => `${fmtDay(iso)} ${fmtTime(iso)}`;
    const sugg = p.suggestions.map((s) => `<p class="suggestion">${esc(t("budget.move", "", { activity: t("activity." + s.activity), from: when(s.from_start), to: when(s.to_start), before: fmtNum(s.activity_pct_before), after: fmtNum(s.activity_pct_after) }))}</p>`).join("");
    const alts = p.alternatives.map((a) => `<p class="suggestion">${esc(t("budget.alt", "", { activity: t("activity." + a.activity), current: when(a.current_start), cur: fmtNum(a.current_pct), alt: when(a.alternative_start), altpct: fmtNum(a.alternative_pct) }))}</p>`).join("");
    box.innerHTML = `<h2>${esc(t("budget.resultTitle"))}</h2>
      <p class="small muted">${esc(t("budget.window", "", { start: when(p.day_start), end: when(p.window_end), hours: fmtNum(p.window_hours, 1) }))}</p>
      <p>${esc(t("budget.summary", "", { mid: fmtNum(p.before_pct.mid), low: fmtNum(p.before_pct.low), high: fmtNum(p.before_pct.high) }))}</p>
      <div class="meter">${meter(t("budget.before"), p.before_pct, "")}${meter(t("budget.after"), p.after_pct, "after")}</div>
      <p class="small muted">${esc(t("budget.ref"))}</p>
      ${sugg || `<p><strong>${esc(t("budget.nomove"))}</strong></p>`}${alts}
      <div class="row-actions"><button type="button" class="btn btn-quiet" id="ics">${esc(t("budget.ics"))}</button><button type="button" class="btn btn-quiet" id="share">${esc(t("budget.share"))}</button></div>`;
    applyStyles(box);
    $("#ics").addEventListener("click", () => downloadIcs(state, t));
    $("#share").addEventListener("click", () => shareCard(state, t, cityName(state.city)));
  } catch (err) {
    box.innerHTML = `<p class="note">${esc(errorText(err))}</p>`;
  } finally {
    btn.disabled = false;
  }
}

async function loadBudget() {
  fillSamplePlan();
  pickBudgetDay(await ensureForecast());
}

/** Choose Today until the forecast reaches tomorrow evening (the 12 noon run), unless the user picked a day. */
function pickBudgetDay(f) {
  const note = $("#budget-day-note");
  if (state.dayChosen || !f?.hours?.length) return;
  const next = new Date(`${f.generated_at.slice(0, 10)}T00:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  const covered = f.hours[f.hours.length - 1].time.slice(0, 16) >= `${next.toISOString().slice(0, 10)}T22:00`;
  $(`#budget-form input[name=day][value="${covered ? "tomorrow" : "today"}"]`).checked = true;
  note.hidden = covered;
  note.textContent = covered ? "" : t("budget.tomorrowLater");
}

/* ---------- Compare ---------- */
async function loadCompare() {
  const box = $("#compare-summary");
  box.textContent = t("status.loading");
  try {
    const wx = await api.getWeatherMany(state.cities);
    const d = await api.compare({ weather: wx });
    const best = d.cities.find((c) => c.key === d.best);
    const worst = d.cities.find((c) => c.key === d.worst);
    box.innerHTML = best && worst ? `<p>${esc(t("compare.summary", "", { best: cityName(best.key), bestv: fmtNum(best.next.p50), worst: cityName(worst.key), worstv: fmtNum(worst.next.p50) }))}</p><p class="small muted">${esc(t("compare.note"))}</p>` : "";
    $("#compare-grid").innerHTML = d.cities.map((c) => {
      const badge = c.key === d.best ? `<span class="badge best">${esc(t("compare.best"))}</span>` : c.key === d.worst ? `<span class="badge worst">${esc(t("compare.worst"))}</span>` : "";
      const body = c.validated
        ? `<p>${categoryBadge(c.next.category)} ${esc(t("compare.next", "", { v: fmtNum(c.next.p50), lo: fmtNum(c.next.p10), hi: fmtNum(c.next.p90) }))}</p>
           ${spark(c.hours, esc(t("compare.spark", "", { city: cityName(c.key) })))}
           <p class="small">${esc(t("compare.lowest", "", { time: fmtDateTime(c.lowest.time), v: fmtNum(c.lowest.p50) }))}</p>`
        : `<p class="small">${esc(t("compare.unvalidated"))}</p>`;
      return `<article class="card city-card"><h2 class="h3">${esc(cityName(c.key))} ${badge}</h2>${body}<a class="small" href="#/forecast?city=${c.key}">${esc(t("compare.open"))}</a></article>`;
    }).join("");
  } catch (err) {
    box.textContent = `${t("status.error")} ${errorText(err)}`;
  }
}

/* ---------- Track record ---------- */
function insightText(item) {
  const p = { ...item.params };
  for (const k of ["best", "worst"]) if (p[k]) p[k] = cityName(p[k]);
  if (p.cities) p.cities = listFmt(p.cities.map(cityName));
  if (p.category) p.category = t("cat." + p.category);
  for (const k of ["coverage", "gain"]) if (p[k] != null) p[k] = fmtPct(p[k]);
  for (const k of ["best_mae", "worst_mae", "first", "last", "model", "clim"]) if (p[k] != null) p[k] = fmtNum(p[k], 1);
  return t("insight." + item.key, "", p);
}

function table(caption, head, rows) {
  return `<div class="table-wrap" tabindex="0" role="region" aria-label="${esc(caption)}"><table><caption>${esc(caption)}</caption><thead><tr>${head.map((h, i) => `<th scope="col"${i ? ' class="num"' : ""}>${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((r) => `<tr>${r.map((c, i) => (i ? `<td class="num">${esc(c)}</td>` : `<th scope="row">${esc(c)}</th>`)).join("")}</tr>`).join("")}</tbody></table></div>`;
}

async function loadTrack() {
  try {
    const data = await api.trackRecord(state.city, $("#track-date").value);
    const s = data.series;
    $("#track-legend").innerHTML = chartLegend(["median", "band", "observed"]);
    if (s && s.hours.length) {
      const inside = s.hours.filter(([, lo, , hi, o]) => o >= lo && o <= hi).length;
      const mae = s.hours.reduce((a, [, , m, , o]) => a + Math.abs(m - o), 0) / s.hours.length;
      const summary = t("track.summary", "", { n: fmtNum(s.hours.length), inside: fmtNum(inside), mae: fmtNum(mae), city: cityName(state.city) });
      trackChart($("#track-chart"), s.hours, summary);
      $("#track-summary").textContent = summary;
    } else {
      $("#track-chart").replaceChildren();
      $("#track-summary").textContent = t("track.nodata");
    }
    renderTrackSummary(data.summary);
  } catch (err) {
    $("#track-summary").textContent = `${t("status.error")} ${errorText(err)}`;
  }
}

function renderTrackSummary(sum) {
  $("#track-insights").innerHTML = sum.insight_items.map((i) => `<li>${esc(insightText(i))}</li>`).join("");
  const sc = sum.scenarios;
  const bands = Object.keys(sc.single.by_horizon_band);
  const scen = ["full", "single", "none"];
  const names = Object.fromEntries(scen.map((k) => [k, t("scenario." + k)]));
  const hrs = (b) => t("track.hoursLabel", "", { b });
  barChart($("#cal-chart"), bands.map((b) => ({ label: hrs(b), values: scen.map((k) => sc[k].by_horizon_band[b].interval.coverage) })), ["bar-a", "bar-b", "bar-c"], t("track.calAlt"), { max: 1, target: 0.8, pct: true });
  $("#cal-table").innerHTML = `<p class="small muted">${esc(t("track.calNote"))}</p>` + table(t("track.calTitle"), [t("track.hoursAhead"), ...scen.map((k) => names[k])], bands.map((b) => [hrs(b), ...scen.map((k) => fmtPct(sc[k].by_horizon_band[b].interval.coverage, 1))]));
  const err = (b) => sc.single.by_horizon_band[b];
  barChart($("#err-chart"), bands.map((b) => ({ label: hrs(b), values: [err(b).model.mae, err(b).persistence?.mae, err(b).climatology.mae] })), ["bar-a", "bar-b", "bar-c"], t("track.errAlt"));
  $("#err-table").innerHTML = `<p class="small muted">${esc(t("track.errNote"))}</p>` + table(t("track.errTitle"), [t("track.hoursAhead"), t("track.model"), t("track.persistence"), t("track.climatology")], bands.map((b) => [hrs(b), fmtNum(err(b).model.mae, 1), fmtNum(err(b).persistence.mae, 1), fmtNum(err(b).climatology.mae, 1)]));

  const d = sum.decision.overall;
  const city = sum.decision.by_city[state.city];
  const line = (x, label) => (x ? `<li>${esc(t("track.vs", "", { label, pct: fmtNum(x.exposure_avoided_pct, 1), lo: fmtNum(x.ci95[0], 1), hi: fmtNum(x.ci95[1], 1), oracle: fmtNum(x.oracle_avoided_pct, 1) }))}</li>` : "");
  $("#track-decision").innerHTML = `<p class="small">${esc(t("track.setup"))}</p><p><strong>${esc(t("track.allcities", "", { days: fmtNum(d.days) }))}</strong></p>
    <ul>${line(d.vs_random, t("track.random"))}${line(d.vs_habit_07, t("track.habit07"))}${line(d.vs_habit_18, t("track.habit18"))}</ul>
    ${city ? `<p><strong>${esc(t("track.thiscity", "", { city: cityName(state.city), days: fmtNum(city.days) }))}</strong></p><ul>${line(city.vs_random, t("track.random"))}${line(city.vs_habit_18, t("track.habit18"))}</ul>` : ""}`;

  const f = (m) => (m ? fmtNum(m.mae, 1) : "-");
  $("#track-tables").innerHTML = `<p class="small muted">${esc(t("track.tableNote"))}</p>` + [
    table(t("track.byScenario"), [t("track.scenario"), t("track.model"), t("track.rf"), t("track.persistence"), t("track.climatology"), t("track.coverage")],
      scen.map((k) => [names[k], f(sc[k].overall.model), f(sc[k].overall.random_forest), f(sc[k].overall.persistence), f(sc[k].overall.climatology), fmtPct(sc[k].overall.interval.coverage, 1)])),
    table(t("track.byCity"), [t("track.city"), t("track.model"), t("track.persistence"), t("track.climatology"), t("track.coverage")],
      Object.entries(sc.single.by_city).map(([k, v]) => [cityName(k), f(v.model), f(v.persistence), f(v.climatology), fmtPct(v.interval.coverage, 1)])),
    table(t("track.byCategory"), [t("track.observedCat"), t("track.hours"), t("track.model"), t("track.coverage")],
      Object.entries(sc.single.by_category).map(([k, v]) => [t("cat." + k), fmtNum(v.n), f(v.model), fmtPct(v.interval.coverage, 1)])),
  ].join("");
}

/* ---------- Health ---------- */
async function loadHealth() {
  $("#health-table").innerHTML = table(t("health.allTitle"), [t("table.category"), t("health.range"), t("health.cpcb"), t("health.general"), t("health.sensitive")],
    CATEGORIES.map((c) => [t("cat." + c.key), `${fmtNum(c.lo)}-${fmtNum(c.hi)}`, t("cpcb." + c.key), t("adv.gen." + c.key), t("adv.sens." + c.key)]));
  $("#health-table").querySelectorAll("td").forEach((td) => { td.style.whiteSpace = "normal"; td.classList.remove("num"); });
  const f = await ensureForecast();
  if (f) renderAdvice();
}

async function loadAbout() { howNumbers(); }

const loaders = {
  home: loadHome, forecast: () => loadForecast(), why: loadWhy, budget: loadBudget, compare: loadCompare,
  track: loadTrack, health: loadHealth, about: loadAbout, faq: howNumbers,
};

/* ---------- Read aloud ---------- */
function speechText() {
  return [$("#forecast-summary").textContent, $("#clear-result").textContent, $("#reliability").textContent].filter(Boolean).join(" ");
}

function renderSpeech(s) {
  const btn = $("#speak");
  btn.textContent = t(s === "idle" ? "speak.start" : "speak.stop");
  btn.setAttribute("aria-pressed", String(s !== "idle"));
  const pause = $("#speak-pause");
  pause.hidden = s === "idle";
  pause.textContent = t(s === "paused" ? "speak.resume" : "speak.pause");
  $("#speak-status").textContent = t("speak.state." + s);
}

/* ---------- CSV ---------- */
function downloadCsv() {
  const f = state.forecast;
  if (!f) return;
  const rows = [["time_ist", "p10", "p50", "p90", "category"], ...f.hours.map((h) => [h.time, h.p10, h.p50, h.p90, h.category])];
  const blob = new Blob([rows.map((r) => r.join(",")).join("\n") + "\n"], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = `vayuwise-${f.city}-forecast.csv`;
  document.body.appendChild(a); a.click(); a.remove();
}

/* ---------- Boot ---------- */
async function rerender() {
  setCityNames();
  $("#legend").innerHTML = legendHTML();
  activityOptions($("#clear-activity"), $("#clear-activity").value || "walk");
  relabelActivityRows();
  applyTheme(document.documentElement.dataset.theme);
  state.forecast = null;
  renderSpeech(speechState());
  await route();
}

function wireEvents() {
  // The hash router owns location.hash, so the skip link moves focus itself instead of navigating.
  $(".skip-link").addEventListener("click", (e) => {
    e.preventDefault();
    (document.querySelector(".page:not([hidden]) .page-h1") || $("#main")).focus();
  });
  $("#city").addEventListener("change", (e) => {
    stopSpeech();
    state.city = e.target.value; store("vayuwise:city", state.city);
    state.forecast = null; setCityNames(); syncUrl();
    loaders[state.route]?.();
  });
  $("#lang").addEventListener("change", async (e) => {
    stopSpeech();
    store("vayuwise:lang", e.target.value);
    await setLang(e.target.value);
    $$("#city option").forEach((o) => { o.textContent = cityName(o.value); });
    await rerender();
  });
  $("#theme").addEventListener("click", () => {
    const theme = $("#theme").getAttribute("aria-pressed") === "true" ? "light" : "dark";
    store("vayuwise:theme", theme); applyTheme(theme);
  });
  $("#menu-toggle").addEventListener("click", () => {
    const open = !$("#site-menu").classList.contains("open");
    $("#site-menu").classList.toggle("open", open);
    $("#menu-toggle").setAttribute("aria-expanded", String(open));
  });
  $("#reading-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#current-aqi");
    const v = Number(input.value);
    if (!input.value || !(v >= 1 && v <= 500)) {
      input.setAttribute("aria-invalid", "true"); status(t("reading.invalid")); input.focus(); return;
    }
    input.removeAttribute("aria-invalid");
    state.reading = Math.round(v); state.forecast = null; syncUrl();
    loadForecast();
  });
  $("#reading-clear").addEventListener("click", () => { $("#current-aqi").value = ""; state.reading = null; state.forecast = null; syncUrl(); loadForecast(true); });
  $("#clear-activity").addEventListener("change", () => loadForecast());
  $("#clear-duration").addEventListener("change", () => loadForecast());
  $("#advice-profile").addEventListener("change", renderAdvice);
  $("#why-hour").addEventListener("change", explainHour);
  $("#why-lime").addEventListener("change", explainHour);
  $("#table-toggle").addEventListener("click", (e) => {
    const wrap = $("#forecast-table-wrap");
    wrap.hidden = !wrap.hidden;
    if (!wrap.hidden && state.forecast) renderTable(state.forecast);
    e.currentTarget.setAttribute("aria-expanded", String(!wrap.hidden));
    e.currentTarget.textContent = t(wrap.hidden ? "forecast.table" : "forecast.tableHide");
  });
  onSpeechChange(renderSpeech);
  $("#speak").addEventListener("click", () => {
    if (speechState() === "idle") startSpeech(speechText(), speechLang()); else stopSpeech();
  });
  $("#speak-pause").addEventListener("click", togglePause);
  $("#csv").addEventListener("click", downloadCsv);
  $("#needs-go").addEventListener("click", () => { $("#current-aqi").focus(); $("#current-aqi").scrollIntoView({ block: "center" }); });
  $("#add-activity").addEventListener("click", () => {
    if ($("#activities").children.length < 6) $("#activities").append(activityRow({ activity: "walk", start: "07:00", minutes: 30, movable: true }));
    updateAdd();
  });
  $("#budget-form").addEventListener("submit", submitPlan);
  $$("#budget-form input[name=day]").forEach((r) => r.addEventListener("change", () => {
    state.dayChosen = true; $("#budget-day-note").hidden = true;
  }));
  $("#track-date").addEventListener("change", loadTrack);
  window.addEventListener("hashchange", route);
}

async function boot() {
  showPage(parseHash().route);  // show the right page before any fetch: no layout shift
  wireEvents();  // listeners first, so nothing a visitor does while loading is lost
  const savedLang = store("vayuwise:lang") || "en";
  $("#lang").value = savedLang;
  await setLang(savedLang);
  applyTheme(store("vayuwise:theme"));
  activityOptions($("#clear-activity"), "walk");
  renderSpeech("idle");
  if (!speechSupported()) $("#speak").hidden = true;

  state.cities = await api.getCities().catch(() => []);
  const saved = store("vayuwise:city");
  if (state.cities.some((c) => c.key === saved)) state.city = saved;
  $("#city").replaceChildren(...state.cities.map((c) => {
    const o = document.createElement("option");
    o.value = c.key; o.textContent = cityName(c.key); o.selected = c.key === state.city;
    return o;
  }));
  setCityNames();
  fillSamplePlan();


  modelInfo().then((info) => {
    if (info) $("#model-line").textContent = t("footer.model", "", { version: info.model_version, train: info.training_window.slice(0, 4) + "-" + info.training_window.slice(-16, -12) });
  });
  await route();
  document.documentElement.dataset.ready = "true";
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
}

boot();
