// Hand-built SVG charts. Text labels live in HTML legends (not on the plot) so nothing is clipped
// and every label uses the page font and language.

import { fmtDay, fmtNum, fmtTime, t } from "./i18n.js?v=5";

const NS = "http://www.w3.org/2000/svg";
export const CATEGORIES = [
  { key: "good", lo: 0, hi: 50 },
  { key: "satisfactory", lo: 51, hi: 100 },
  { key: "moderate", lo: 101, hi: 200 },
  { key: "poor", lo: 201, hi: 300 },
  { key: "very_poor", lo: 301, hi: 400 },
  { key: "severe", lo: 401, hi: 500 },
];

// One distinct shape per category so colour is never the only cue.
const SHAPES = {
  good: '<circle cx="7" cy="7" r="6"/>',
  satisfactory: '<rect x="1" y="1" width="12" height="12" rx="2"/>',
  moderate: '<path d="M7 1 13 13H1Z"/>',
  poor: '<path d="M7 0 14 7 7 14 0 7Z"/>',
  very_poor: '<path d="M4 1h6l3 6-3 6H4L1 7Z"/>',
  severe: '<path d="M2 2 12 12M12 2 2 12" stroke-width="3" stroke="currentColor"/>',
};

export function categoryOf(aqi) {
  const v = Math.round(Math.min(Math.max(aqi, 0), 500));
  return CATEGORIES.find((c) => v <= c.hi) || CATEGORIES[5];
}

export function categoryBadge(key) {
  return `<span class="cat"><svg viewBox="0 0 14 14" aria-hidden="true" class="cat-${key}">${SHAPES[key]}</svg>${t("cat." + key)}</span>`;
}

export function legendHTML() {
  return CATEGORIES.map((c) => `<span>${categoryBadge(c.key)} <span class="muted">${fmtNum(c.lo)}-${fmtNum(c.hi)}</span></span>`).join("");
}

const KEYS = {
  now: '<line x1="2" y1="7" x2="26" y2="7" class="k-now"/>',
  clear: '<rect x="2" y="1" width="24" height="12" class="k-clear"/>',
  median: '<line x1="2" y1="7" x2="26" y2="7" class="k-median"/>',
  band: '<rect x="2" y="2" width="24" height="10" class="k-band"/>',
  observed: '<line x1="2" y1="7" x2="26" y2="7" class="k-obs"/>',
};

/** HTML legend for chart marks, e.g. ["now", "clear", "median", "band"]. */
export function chartLegend(keys) {
  return keys.map((k) => `<span><svg viewBox="0 0 28 14" aria-hidden="true">${KEYS[k]}</svg>${t("legend." + k)}</span>`).join("");
}

function el(name, attrs = {}, parent = null) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function frame(width, height, label) {
  return el("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": label, preserveAspectRatio: "none" });
}

function scale(points, width, height, pad) {
  const n = points.length;
  const ymax = Math.min(500, Math.max(100, ...points.map((p) => Math.max(p.hi ?? 0, p.mid ?? 0, p.obs ?? 0))) * 1.1);
  const x = (i) => pad.l + (i * (width - pad.l - pad.r)) / Math.max(n - 1, 1);
  const y = (v) => pad.t + (1 - Math.min(v, ymax) / ymax) * (height - pad.t - pad.b);
  return { x, y, ymax };
}

function categoryBands(svg, y, ymax, width, pad) {
  for (const c of CATEGORIES) {
    if (c.lo > ymax) continue;
    const top = y(Math.min(c.hi, ymax));
    const bottom = y(Math.max(c.lo - 1, 0));
    el("rect", { x: pad.l, y: top, width: width - pad.l - pad.r, height: Math.max(bottom - top, 0), class: `cat-bg cat-${c.key}` }, svg);
  }
}

function axes(svg, points, x, y, ymax, width, height, pad) {
  const step = ymax > 300 ? 100 : 50;
  for (let v = 0; v <= ymax; v += step) {
    el("line", { x1: pad.l, x2: width - pad.r, y1: y(v), y2: y(v), class: "grid" }, svg);
    el("text", { x: pad.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = fmtNum(v);
  }
  points.forEach((p, i) => {
    const d = new Date(p.time);
    if (d.getHours() % 6 !== 0) return;
    el("line", { x1: x(i), x2: x(i), y1: pad.t, y2: height - pad.b, class: "grid" }, svg);
    el("text", { x: x(i), y: height - pad.b + 18, "text-anchor": "middle" }, svg).textContent =
      d.getHours() === 0 ? fmtDay(p.time) : fmtTime(p.time);
  });
  el("line", { x1: pad.l, x2: width - pad.r, y1: height - pad.b, y2: height - pad.b, class: "axis" }, svg);
}

const line = (pts, x, y, key) => pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
const area = (pts, x, y) => line(pts, x, y, "hi") + pts.map((p, i) => [i, p]).reverse().map(([i, p]) => `L${x(i).toFixed(1)},${y(p.lo).toFixed(1)}`).join("") + "Z";

/** Forecast: category bands, 80% band, median, a "now" line and the Clear Hour window. */
export function forecastChart(container, hours, clear, label, size = { w: 960, h: 320 }) {
  const pad = { l: 44, r: 44, t: 10, b: 30 };
  const pts = hours.map((h) => ({ time: h.time, lo: h.p10, mid: h.p50, hi: h.p90 }));
  const { x, y, ymax } = scale(pts, size.w, size.h, pad);
  const svg = frame(size.w, size.h, label);
  categoryBands(svg, y, ymax, size.w, pad);
  axes(svg, pts, x, y, ymax, size.w, size.h, pad);
  if (clear) {
    const i0 = pts.findIndex((p) => p.time === clear.start);
    const n = Math.max(1, Math.round((new Date(clear.end) - new Date(clear.start)) / 3.6e6));
    if (i0 >= 0) {
      const x0 = x(i0), x1 = x(Math.min(i0 + n, pts.length - 1));
      el("rect", { x: x0, y: pad.t, width: Math.max(x1 - x0, 6), height: size.h - pad.t - pad.b, class: "clear-mark" }, svg);
    }
  }
  el("path", { d: area(pts, x, y), class: "band" }, svg);
  el("path", { d: line(pts, x, y, "mid"), class: "median" }, svg);
  el("line", { x1: x(0), x2: x(0), y1: pad.t, y2: size.h - pad.b, class: "now" }, svg);
  container.replaceChildren(svg);
  container.setAttribute("aria-busy", "false");
}

/** Track record: forecast band + median vs observed (filled dot = inside the band). */
export function trackChart(container, rows, label) {
  const w = 960, h = 320, pad = { l: 44, r: 44, t: 10, b: 30 };
  const pts = rows.map(([time, lo, mid, hi, obs]) => ({ time: `${time}:00:00`, lo, mid, hi, obs }));
  const { x, y, ymax } = scale(pts, w, h, pad);
  const svg = frame(w, h, label);
  categoryBands(svg, y, ymax, w, pad);
  axes(svg, pts, x, y, ymax, w, h, pad);
  el("path", { d: area(pts, x, y), class: "band" }, svg);
  el("path", { d: line(pts, x, y, "mid"), class: "median" }, svg);
  el("path", { d: line(pts, x, y, "obs"), class: "observed" }, svg);
  pts.forEach((p, i) => {
    el("circle", { cx: x(i), cy: y(p.obs), r: 3.4, class: p.obs >= p.lo && p.obs <= p.hi ? "obs-in" : "obs-out" }, svg);
  });
  container.replaceChildren(svg);
}

/** Grouped bars. groups: [{label, values: [..]}], series: class names; optional target line. */
export function barChart(container, groups, series, label, { max, target, pct = false } = {}) {
  const w = 640, h = 260, pad = { l: 44, r: 10, t: 10, b: 30 };
  const top = max ?? Math.ceil((Math.max(...groups.flatMap((g) => g.values.filter((v) => v != null))) * 1.15) / 20) * 20;
  const y = (v) => pad.t + (1 - v / top) * (h - pad.t - pad.b);
  const svg = frame(w, h, label);
  for (let i = 0; i <= 4; i++) {
    const v = (top * i) / 4;
    el("line", { x1: pad.l, x2: w - pad.r, y1: y(v), y2: y(v), class: "grid" }, svg);
    el("text", { x: pad.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = pct ? `${fmtNum(v * 100)}%` : fmtNum(v);
  }
  const gw = (w - pad.l - pad.r) / groups.length;
  const bw = (gw * 0.75) / series.length;
  groups.forEach((g, gi) => {
    g.values.forEach((v, si) => {
      if (v == null) return;
      const bx = pad.l + gi * gw + gw * 0.125 + si * bw;
      el("rect", { x: bx, y: y(v), width: bw - 2, height: Math.max(y(0) - y(v), 0), class: series[si] }, svg);
    });
    el("text", { x: pad.l + gi * gw + gw / 2, y: h - pad.b + 18, "text-anchor": "middle" }, svg).textContent = g.label;
  });
  if (target != null) el("line", { x1: pad.l, x2: w - pad.r, y1: y(target), y2: y(target), class: "target" }, svg);
  el("line", { x1: pad.l, x2: w - pad.r, y1: y(0), y2: y(0), class: "axis" }, svg);
  container.replaceChildren(svg);
}

/** Tiny median + band sparkline for the Compare cards. */
export function spark(hours, label) {
  const w = 300, h = 70;
  const pts = hours.map((p) => ({ lo: p.p10, mid: p.p50, hi: p.p90 }));
  const top = Math.max(100, ...pts.map((p) => p.hi)) * 1.05;
  const x = (i) => (i * w) / Math.max(pts.length - 1, 1);
  const y = (v) => h - (v / top) * h;
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="${label}">
    <path class="band" d="${area(pts, x, y)}"/><path class="median" d="${line(pts, x, y, "mid")}"/></svg>`;
}

/** Driver contributions across hours as an HTML grid: wrapping labels, bars per hour. */
export function driverStrip(container, strip, names) {
  const groups = Object.keys(names);
  const maxAbs = Math.max(5, ...strip.flatMap((s) => groups.map((g) => Math.abs(s[g]))));
  const rows = groups.map((g) => {
    const cells = strip.map((s) => {
      const v = s[g];
      const hgt = (Math.abs(v) / maxAbs) * 50;
      const pos = v >= 0 ? `bottom:50%;height:${hgt}%` : `top:50%;height:${hgt}%`;
      return `<span class="strip-cell"><span class="strip-bar ${v >= 0 ? "up" : "down"}" data-style="${pos}"></span></span>`;
    }).join("");
    return `<span class="strip-label">${names[g]}</span><div class="strip-row" aria-hidden="true">${cells}</div>`;
  }).join("");
  const ticks = strip.filter((_, i) => i % 6 === 0).map((s) => `<span>${fmtTime(s.time)}</span>`).join("");
  container.innerHTML = `<div class="strip-grid">${rows}<span></span><div class="strip-axis" aria-hidden="true">${ticks}</div></div>`;
  container.querySelectorAll("[data-style]").forEach((n) => {
    for (const part of n.dataset.style.split(";")) { const [k, v] = part.split(":"); n.style.setProperty(k, v); }
  });
}
