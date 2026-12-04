// Vayuwise front end: plain ES modules, no framework.

import * as api from "./api.js";
import { CATEGORIES, categoryBadge, categoryOf, driverStrip, forecastChart, legendHTML, trackChart } from "./chart.js";
import { fmtDay, fmtTime, lang, setLang, speechLang, t } from "./i18n.js";
import { downloadIcs, shareCard } from "./share.js";

const $ = (sel) => document.querySelector(sel);
const ACTIVITIES = ["walk", "brisk_walk", "jog", "run", "cycling", "commute", "desk", "sleep"];
const state = { city: "delhi", cities: [], reading: null, forecast: null, track: null, plan: null };

const weather = () => api.getWeather(state.cities.find((c) => c.key === state.city));

function store(key, value) {
  try {
    if (value === undefined) return window.localStorage.getItem(key);
    window.localStorage.setItem(key, value);
  } catch { /* storage unavailable: preferences just won't persist */ }
  return null;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function status(msg) { $("#status").textContent = msg || ""; }

function activityOptions(select, selected) {
  select.replaceChildren(...ACTIVITIES.map((a) => {
    const o = document.createElement("option");
    o.value = a; o.textContent = t("activity." + a); o.selected = a === selected;
    return o;
  }));
}

/* ---------- Theme ---------- */
function applyTheme(theme) {
  const root = document.documentElement;
  if (theme) root.dataset.theme = theme; else delete root.dataset.theme;
  const dark = theme ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  const btn = $("#theme");
  btn.setAttribute("aria-pressed", String(dark));
  btn.firstElementChild.textContent = t(dark ? "theme.light" : "theme.dark");
}

/* ---------- Forecast ---------- */
async function loadForecast() {
  const chart = $("#forecast-chart");
  chart.setAttribute("aria-busy", "true");
  status(t("status.loading"));
  try {
    const { data, saved } = await api.getForecast({
      city: state.city, current_aqi: state.reading, lang: lang(), weather: await weather(),
      activity: $("#clear-activity").value || "walk",
      duration_minutes: Number($("#clear-duration").value || 60),
      profile: $("#advice-profile").value || "runner",
    });
    state.forecast = data;
    status(saved ? t("status.saved", "", { time: new Date(saved).toLocaleTimeString() }) : "");
    renderForecast();
    loadWhy();
  } catch (err) {
    chart.setAttribute("aria-busy", "false");
    status(`${t("status.error")} ${err.message}`);
  }
}

function renderForecast() {
  const f = state.forecast;
  if (!f) return;
  const a = f.anchor;
  const chip = $("#source-chip");
  chip.dataset.tier = a.tier;
  chip.textContent = t("tier." + a.tier);
  let detail = a.label;
  if (a.tier === "observed") {
    detail = t("anchor.observed", "", {
      value: Math.round(a.value), n: a.n_stations, station: a.station, km: a.station_distance_km,
      time: fmtTime(a.observed_at), mins: a.freshness_minutes,
    });
  } else if (a.tier === "user") {
    detail = t("anchor.user", "", { value: Math.round(a.value) });
  } else {
    detail = t("anchor.none");
  }
  $("#anchor-detail").textContent = detail;

  if (!f.reliability.validated) {
    $("#forecast-chart").replaceChildren();
    $("#forecast-chart").setAttribute("aria-busy", "false");
    $("#forecast-summary").textContent = t("forecast.unvalidated", "", { city: f.city_name });
    $("#reliability").textContent = f.reliability.note;
    $("#clear-result").textContent = t("forecast.unvalidated", "", { city: f.city_name });
    $("#forecast-table-wrap").replaceChildren();
    renderAdvice();
    return;
  }

  const hours = f.hours;
  const clear = f.clear_hour ? f.clear_hour.best : null;
  const peak = hours.reduce((m, h) => (h.p50 > m.p50 ? h : m), hours[0]);
  const low = hours.reduce((m, h) => (h.p50 < m.p50 ? h : m), hours[0]);
  const summary = t("forecast.summary", "", {
    city: f.city_name,
    first: Math.round(hours[0].p50), firstCat: t("cat." + hours[0].category),
    peak: Math.round(peak.p50), peakTime: `${fmtDay(peak.time)} ${fmtTime(peak.time)}`,
    low: Math.round(low.p50), lowTime: `${fmtDay(low.time)} ${fmtTime(low.time)}`,
  });
  forecastChart($("#forecast-chart"), hours, clear, `${t("forecast.title")}: ${summary}`);
  $("#forecast-summary").textContent = summary;
  $("#reliability").textContent = f.reliability.note;
  renderTable();
  renderClear();
  renderAdvice();
  fillWhyHours();
}

function renderTable() {
  const f = state.forecast;
  const rows = f.hours.map((h) => `<tr><th scope="row">${esc(fmtDay(h.time))} ${esc(fmtTime(h.time))}</th>
    <td class="num">${Math.round(h.p50)}</td><td class="num">${Math.round(h.p10)}-${Math.round(h.p90)}</td>
    <td>${categoryBadge(h.category)}</td></tr>`).join("");
  $("#forecast-table-wrap").innerHTML = `<table><caption>${esc(t("table.caption", "", { city: f.city_name }))}</caption>
    <thead><tr><th scope="col">${esc(t("table.time"))}</th><th scope="col" class="num">${esc(t("table.median"))}</th>
    <th scope="col" class="num">${esc(t("table.band"))}</th><th scope="col">${esc(t("table.category"))}</th></tr></thead>
    <tbody>${rows}</tbody></table>`;
}

function renderClear() {
  const c = state.forecast.clear_hour;
  const box = $("#clear-result");
  if (!c) { box.textContent = t("clear.none"); return; }
  box.innerHTML = `<p class="big"><strong>${esc(fmtDay(c.best.start))}, ${esc(fmtTime(c.best.start))} - ${esc(fmtTime(c.best.end))}</strong>
    ${categoryBadge(categoryOf(c.best.mean_aqi).key)} <span class="muted">(${t("clear.aqi")} ~${Math.round(c.best.mean_aqi)}, ${t("clear.range")} ${Math.round(c.best.mean_low)}-${Math.round(c.best.mean_high)})</span></p>
    <p>${esc(t("clear.better", "", { pct: Math.round(c.exposure_saving_pct), worst: `${fmtTime(c.worst.start)} - ${fmtTime(c.worst.end)}` }))}</p>
    <p class="small">${esc(t("clear.band." + c.band))} ${esc(c.reliability_note)}</p>`;
}

function renderAdvice() {
  const f = state.forecast;
  if (!f) return;
  const p = $("#advice-profile").value;
  $("#advice-result").innerHTML = `<p>${categoryBadge(f.advice.category)} <span class="muted">${esc(t("advice.next"))}</span></p>
    <p><strong>${esc(f.advice[p])}</strong></p>
    <p class="small"><span class="muted">${esc(t("advice.cpcb"))}</span> ${esc(f.advice.cpcb_health_statement)}</p>`;
}

/* ---------- Why ---------- */
function fillWhyHours() {
  const sel = $("#why-hour");
  const prev = sel.value;
  const hours = state.forecast.hours;
  sel.replaceChildren(...hours.map((h) => {
    const o = document.createElement("option");
    o.value = h.time; o.textContent = `${fmtDay(h.time)} ${fmtTime(h.time)} (~${Math.round(h.p50)})`;
    return o;
  }));
  const preferred = state.forecast.clear_hour?.best.start;
  sel.value = hours.some((h) => h.time === prev) ? prev : preferred || hours[0].time;
}

async function loadWhy() {
  if (!state.forecast?.reliability.validated) { $("#why-result").textContent = ""; return; }
  const box = $("#why-result");
  box.setAttribute("aria-busy", "true");
  try {
    const e = await api.explain({
      city: state.city, hour: $("#why-hour").value, current_aqi: state.reading,
      lang: lang(), lime: $("#why-lime").checked, weather: await weather(),
    });
    const max = Math.max(5, ...e.drivers.map((d) => Math.abs(d.points)));
    const bars = (list) => `<ul class="drivers">${list.map((d) => {
      const w = (Math.abs(d.points) / max) * 50;
      const pos = d.points >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%`;
      return `<li class="driver"><strong>${esc(d.name)}</strong>
        <div class="bar" role="img" aria-label="${esc(d.sentence)}"><span class="${d.points >= 0 ? "up" : "down"}" data-style="${pos}"></span></div>
        <p>${esc(d.sentence)}</p></li>`;
    }).join("")}</ul>`;
    box.innerHTML = `<p>${esc(e.base_sentence)}</p>
      <p><strong>${esc(t("why.result", "", { value: Math.round(e.prediction) }))}</strong></p>
      ${bars(e.drivers)}
      ${e.lime ? `<h3>${esc(t("why.limeTitle"))}</h3>${bars(e.lime)}` : ""}
      <p class="small muted">${esc(e.note)}</p>`;
    // Inline style attributes are blocked by our CSP; set geometry through the CSSOM instead.
    box.querySelectorAll("[data-style]").forEach((s) => {
      for (const part of s.dataset.style.split(";")) {
        const [k, v] = part.split(":");
        s.style.setProperty(k, v);
      }
    });
    const names = Object.fromEntries(e.drivers.map((d) => [d.key, d.name]));
    driverStrip($("#why-strip"), e.strip, names, t("why.stripLabel"));
  } catch (err) {
    box.textContent = `${t("status.error")} ${err.message}`;
  } finally {
    box.setAttribute("aria-busy", "false");
  }
}

/* ---------- Saans Budget ---------- */
function activityRow(item = { activity: "run", start: "18:00", minutes: 45, movable: true, earliest: "05:00", latest: "21:00" }) {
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

function updateAdd() {
  $("#add-activity").disabled = $("#activities").children.length >= 6;
}

function readPlan() {
  return [...$("#activities").children].map((li) => {
    const v = (n) => li.querySelector(`[name="${n}"]`);
    const movable = v("movable").checked;
    return {
      activity: v("activity").value, start: v("start").value, minutes: Number(v("minutes").value),
      movable, earliest: movable ? v("earliest").value || null : null, latest: movable ? v("latest").value || null : null,
    };
  });
}

function meter(label, pct, cls) {
  const scale = Math.max(200, pct.high * 1.1);
  const w = (v) => `${Math.min(100, (v / scale) * 100).toFixed(1)}%`;
  return `<div class="meter-row"><span>${esc(label)}</span>
    <div class="meter-track" role="img" aria-label="${esc(t("budget.meterLabel", "", { label, mid: Math.round(pct.mid), low: Math.round(pct.low), high: Math.round(pct.high) }))}">
      <span class="meter-fill ${cls}" data-w="${w(pct.mid)}"></span>
      <span class="meter-band" data-l="${w(pct.low)}" data-w2="${w(pct.high - pct.low)}"></span>
      <span class="meter-ref" data-l="${w(100)}"></span>
    </div><strong>${Math.round(pct.mid)}%</strong></div>`;
}

async function submitPlan(ev) {
  ev.preventDefault();
  const box = $("#budget-result");
  const btn = ev.submitter;
  if (btn) btn.disabled = true;
  try {
    const p = await api.plan({ city: state.city, activities: readPlan(), current_aqi: state.reading, profile: $("#budget-profile").value, lang: lang(), weather: await weather() });
    state.plan = p;
    const sugg = p.suggestions.map((s) => `<p class="suggestion">${esc(t("budget.move", "", {
      activity: t("activity." + s.activity), from: fmtTime(s.from_start), to: `${fmtDay(s.to_start)} ${fmtTime(s.to_start)}`,
      before: Math.round(s.activity_pct_before), after: Math.round(s.activity_pct_after),
    }))}</p>`).join("");
    box.innerHTML = `<p>${esc(t("budget.summary", "", { mid: Math.round(p.before_pct.mid), low: Math.round(p.before_pct.low), high: Math.round(p.before_pct.high) }))}</p>
      <div class="meter">${meter(t("budget.before"), p.before_pct, "")}${meter(t("budget.after"), p.after_pct, "after")}</div>
      <p class="small muted">${esc(t("budget.ref"))}</p>
      ${sugg || `<p>${esc(t("budget.nomove"))}</p>`}
      <div class="row-actions">
        <button type="button" class="btn btn-quiet" id="ics">${esc(t("budget.ics"))}</button>
        <button type="button" class="btn btn-quiet" id="share">${esc(t("budget.share"))}</button>
      </div>`;
    box.querySelectorAll(".meter-fill").forEach((s) => s.style.setProperty("width", s.dataset.w));
    box.querySelectorAll(".meter-band").forEach((s) => { s.style.setProperty("left", s.dataset.l); s.style.setProperty("width", s.dataset.w2); });
    box.querySelectorAll(".meter-ref").forEach((s) => s.style.setProperty("left", s.dataset.l));
    $("#budget-assumptions").innerHTML = p.assumptions.map((a) => `<li>${esc(a)}</li>`).join("");
    $("#ics").addEventListener("click", () => downloadIcs(state, t));
    $("#share").addEventListener("click", () => shareCard(state, t));
  } catch (err) {
    box.textContent = `${t("status.error")} ${err.message}`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

/* ---------- Track record ---------- */
function pct(v) { return `${Math.round(v * 100)}%`; }

async function loadTrack() {
  try {
    const data = await api.trackRecord(state.city, $("#track-date").value);
    state.track = data;
    const s = data.series;
    if (s && s.hours.length) {
      const inside = s.hours.filter(([, lo, , hi, o]) => o >= lo && o <= hi).length;
      const mae = s.hours.reduce((a, [, , m, , o]) => a + Math.abs(m - o), 0) / s.hours.length;
      const summary = t("track.summary", "", { n: s.hours.length, inside, mae: Math.round(mae), origin: s.origin });
      trackChart($("#track-chart"), s.hours, summary);
      $("#track-summary").textContent = summary;
    } else {
      $("#track-chart").replaceChildren();
      $("#track-summary").textContent = t("track.nodata");
    }
    renderTrackTables(data.summary);
  } catch (err) {
    $("#track-summary").textContent = `${t("status.error")} ${err.message}`;
  }
}

function table(caption, head, rows) {
  return `<div class="table-wrap" tabindex="0" role="region" aria-label="${esc(caption)}"><table><caption>${esc(caption)}</caption><thead><tr>${head.map((h, i) => `<th scope="col"${i ? ' class="num"' : ""}>${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((r) => `<tr>${r.map((c, i) => (i ? `<td class="num">${esc(c)}</td>` : `<th scope="row">${esc(c)}</th>`)).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function renderTrackTables(sum) {
  $("#track-insights").innerHTML = sum.insights.map((i) => `<li>${esc(i)}</li>`).join("");
  const d = sum.decision.overall;
  const city = sum.decision.by_city[state.city];
  const line = (x, label) => x ? `<li>${esc(t("track.vs", "", { label, pct: x.exposure_avoided_pct, lo: x.ci95[0], hi: x.ci95[1], oracle: x.oracle_avoided_pct }))}</li>` : "";
  $("#track-decision").innerHTML = `<p class="small">${esc(sum.decision.setup)}</p>
    <p><strong>${esc(t("track.allcities", "", { days: d.days }))}</strong></p>
    <ul>${line(d.vs_random, t("track.random"))}${line(d.vs_habit_18, t("track.habit18"))}${line(d.vs_habit_07, t("track.habit07"))}</ul>
    ${city ? `<p><strong>${esc(t("track.thiscity", "", { days: city.days }))}</strong></p><ul>${line(city.vs_random, t("track.random"))}${line(city.vs_habit_18, t("track.habit18"))}</ul>` : ""}`;

  const sc = sum.scenarios;
  const names = { full: t("scenario.full"), single: t("scenario.single"), none: t("scenario.none") };
  const f = (m) => (m ? m.mae.toFixed(1) : "-");
  const parts = [
    table(t("track.byScenario"), [t("track.scenario"), t("track.model"), t("track.rf"), t("track.persistence"), t("track.climatology"), t("track.coverage")],
      Object.entries(sc).map(([k, v]) => [names[k], f(v.overall.model), f(v.overall.random_forest), f(v.overall.persistence), f(v.overall.climatology), pct(v.overall.interval.coverage)])),
    table(t("track.byBand"), [t("track.hoursAhead"), t("track.model"), t("track.persistence"), t("track.coverage"), t("track.width")],
      Object.entries(sc.single.by_horizon_band).map(([k, v]) => [k, f(v.model), f(v.persistence), pct(v.interval.coverage), v.interval.mean_width.toFixed(0)])),
    table(t("track.byCity"), [t("track.city"), t("track.model"), t("track.persistence"), t("track.climatology"), t("track.coverage")],
      Object.entries(sc.single.by_city).map(([k, v]) => [k, f(v.model), f(v.persistence), f(v.climatology), pct(v.interval.coverage)])),
    table(t("track.byCategory"), [t("track.observedCat"), "n", t("track.model"), t("track.coverage")],
      Object.entries(sc.single.by_category).map(([k, v]) => [t("cat." + k), String(v.n), f(v.model), pct(v.interval.coverage)])),
  ];
  $("#track-tables").innerHTML = `<p class="small muted">${esc(t("track.tableNote"))}</p>${parts.join("")}`;
}

/* ---------- Read aloud ---------- */
function speak() {
  if (!("speechSynthesis" in window)) { status(t("speak.unsupported")); return; }
  const text = [$("#forecast-summary").textContent, $("#clear-result").textContent].join(" ");
  const u = new SpeechSynthesisUtterance(text);
  u.lang = speechLang();
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}

/* ---------- Boot ---------- */
async function boot() {
  const savedLang = store("vayuwise:lang") || "en";
  $("#lang").value = savedLang;
  await setLang(savedLang);
  applyTheme(store("vayuwise:theme"));
  $("#legend").innerHTML = legendHTML();
  activityOptions($("#clear-activity"), "walk");

  const cities = await api.getCities().catch(() => []);
  state.cities = cities;
  const hash = location.hash.replace("#", "");
  const savedCity = store("vayuwise:city");
  state.city = cities.some((c) => c.key === hash) ? hash : cities.some((c) => c.key === savedCity) ? savedCity : "delhi";
  $("#city").replaceChildren(...cities.map((c) => {
    const o = document.createElement("option");
    o.value = c.key; o.textContent = c.name; o.selected = c.key === state.city;
    return o;
  }));

  const list = $("#activities");
  list.append(activityRow(), activityRow({ activity: "commute", start: "09:00", minutes: 60, movable: false }));
  updateAdd();

  $("#city").addEventListener("change", (e) => {
    state.city = e.target.value; store("vayuwise:city", state.city);
    history.replaceState(null, "", `#${state.city}`);
    loadForecast(); if (state.trackStarted) loadTrack();
  });
  $("#lang").addEventListener("change", async (e) => {
    store("vayuwise:lang", e.target.value);
    await setLang(e.target.value);
    $("#legend").innerHTML = legendHTML();
    activityOptions($("#clear-activity"), $("#clear-activity").value);
    applyTheme(document.documentElement.dataset.theme);
    loadForecast(); if (state.trackStarted) loadTrack();
  });
  $("#theme").addEventListener("click", () => {
    const dark = $("#theme").getAttribute("aria-pressed") !== "true";
    const theme = dark ? "dark" : "light";
    store("vayuwise:theme", theme);
    applyTheme(theme);
  });
  $("#reading-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#current-aqi");
    const v = Number(input.value);
    if (!input.value || !(v >= 1 && v <= 500)) {
      input.setAttribute("aria-invalid", "true");
      status(t("reading.invalid"));
      input.focus();
      return;
    }
    input.removeAttribute("aria-invalid");
    state.reading = Math.round(v);
    loadForecast();
  });
  $("#reading-clear").addEventListener("click", () => { $("#current-aqi").value = ""; state.reading = null; loadForecast(); });
  $("#clear-activity").addEventListener("change", loadForecast);
  $("#clear-duration").addEventListener("change", loadForecast);
  $("#advice-profile").addEventListener("change", renderAdvice);
  $("#why-hour").addEventListener("change", loadWhy);
  $("#why-lime").addEventListener("change", loadWhy);
  $("#table-toggle").addEventListener("click", (e) => {
    const wrap = $("#forecast-table-wrap");
    wrap.hidden = !wrap.hidden;
    e.currentTarget.setAttribute("aria-expanded", String(!wrap.hidden));
    e.currentTarget.textContent = t(wrap.hidden ? "forecast.table" : "forecast.tableHide");
  });
  $("#speak").addEventListener("click", speak);
  $("#add-activity").addEventListener("click", () => {
    if (list.children.length < 6) list.append(activityRow({ activity: "walk", start: "07:00", minutes: 30, movable: true }));
    updateAdd();
  });
  $("#budget-form").addEventListener("submit", submitPlan);
  $("#track-date").addEventListener("change", loadTrack);

  await loadForecast();
  // The Track Record is far down the page: load it only when it comes near the viewport.
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) { io.disconnect(); state.trackStarted = true; loadTrack(); }
    }, { rootMargin: "300px" });
    io.observe($("#track"));
  } else { state.trackStarted = true; loadTrack(); }
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
}

boot();
export { CATEGORIES };
