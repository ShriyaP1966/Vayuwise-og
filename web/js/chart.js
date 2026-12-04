// Hand-built SVG charts: forecast (median + 80% band + category bands) and track record.

import { fmtTime, fmtDay, t } from "./i18n.js";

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
  return CATEGORIES.map((c) => `<span>${categoryBadge(c.key)} <span class="muted">${c.lo}-${c.hi}</span></span>`).join("");
}

function el(name, attrs = {}, parent = null) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function frame(width, height, label) {
  const svg = el("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": label });
  return svg;
}

function scaleFactory(points, width, height, pad) {
  const n = points.length;
  const ymax = Math.min(500, Math.max(100, ...points.map((p) => p.hi ?? p.mid)) * 1.1);
  const x = (i) => pad.l + (i * (width - pad.l - pad.r)) / Math.max(n - 1, 1);
  const y = (v) => pad.t + (1 - Math.min(v, ymax) / ymax) * (height - pad.t - pad.b);
  return { x, y, ymax };
}

function drawCategoryBands(svg, y, ymax, width, pad) {
  for (const c of CATEGORIES) {
    if (c.lo > ymax) continue;
    const top = y(Math.min(c.hi, ymax));
    const bottom = y(Math.max(c.lo - 1, 0));
    el("rect", { x: pad.l, y: top, width: width - pad.l - pad.r, height: Math.max(bottom - top, 0), class: `cat-bg cat-${c.key}` }, svg);
  }
}

function drawAxes(svg, points, x, y, ymax, width, height, pad) {
  const step = ymax > 300 ? 100 : 50;
  for (let v = 0; v <= ymax; v += step) {
    el("line", { x1: pad.l, x2: width - pad.r, y1: y(v), y2: y(v), class: "grid" }, svg);
    el("text", { x: pad.l - 6, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = v;
  }
  points.forEach((p, i) => {
    const d = new Date(p.time);
    if (d.getHours() % 6 !== 0) return;
    el("line", { x1: x(i), x2: x(i), y1: pad.t, y2: height - pad.b, class: "grid" }, svg);
    const label = el("text", { x: x(i), y: height - pad.b + 16, "text-anchor": "middle" }, svg);
    label.textContent = d.getHours() === 0 ? fmtDay(p.time) : fmtTime(p.time);
  });
  el("line", { x1: pad.l, x2: width - pad.r, y1: height - pad.b, y2: height - pad.b, class: "axis" }, svg);
}

function path(points, x, y, key) {
  return points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
}

function bandPath(points, x, y) {
  const top = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.hi).toFixed(1)}`).join("");
  const bottom = points.map((p, i) => [i, p]).reverse().map(([i, p]) => `L${x(i).toFixed(1)},${y(p.lo).toFixed(1)}`).join("");
  return `${top}${bottom}Z`;
}

/** Forecast chart. hours: [{time,p10,p50,p90}], clear: {start,end}|null. */
export function forecastChart(container, hours, clear, label) {
  const width = 720, height = 280, pad = { l: 40, r: 12, t: 12, b: 28 };
  const points = hours.map((h) => ({ time: h.time, lo: h.p10, mid: h.p50, hi: h.p90 }));
  const { x, y, ymax } = scaleFactory(points, width, height, pad);
  const svg = frame(width, height, label);
  drawCategoryBands(svg, y, ymax, width, pad);
  drawAxes(svg, points, x, y, ymax, width, height, pad);
  if (clear) {
    const i0 = points.findIndex((p) => p.time === clear.start);
    const n = Math.max(1, Math.round((new Date(clear.end) - new Date(clear.start)) / 3.6e6));
    if (i0 >= 0) {
      const x0 = x(i0), x1 = x(Math.min(i0 + n, points.length - 1));
      el("rect", { x: x0, y: pad.t, width: Math.max(x1 - x0, 6), height: height - pad.t - pad.b, class: "clear-mark" }, svg);
      el("text", { x: x0 + 4, y: pad.t + 14, class: "clear-label" }, svg).textContent = t("clear.mark");
    }
  }
  el("path", { d: bandPath(points, x, y), class: "band" }, svg);
  el("path", { d: path(points, x, y, "mid"), class: "median" }, svg);
  el("line", { x1: x(0), x2: x(0), y1: pad.t, y2: height - pad.b, class: "now" }, svg);
  el("text", { x: x(0) + 4, y: height - pad.b - 6 }, svg).textContent = t("chart.next");
  container.replaceChildren(svg);
  container.setAttribute("aria-busy", "false");
}

/** Track record chart: forecast band + median vs observed (filled dot = inside band). */
export function trackChart(container, rows, label) {
  const width = 720, height = 280, pad = { l: 40, r: 12, t: 12, b: 28 };
  const points = rows.map(([time, lo, mid, hi, obs]) => ({ time: `${time}:00:00`, lo, mid, hi, obs }));
  const { x, y, ymax } = scaleFactory(points.map((p) => ({ ...p, hi: Math.max(p.hi, p.obs) })), width, height, pad);
  const svg = frame(width, height, label);
  drawCategoryBands(svg, y, ymax, width, pad);
  drawAxes(svg, points, x, y, ymax, width, height, pad);
  el("path", { d: bandPath(points, x, y), class: "band" }, svg);
  el("path", { d: path(points, x, y, "mid"), class: "median" }, svg);
  el("path", { d: path(points, x, y, "obs"), class: "observed" }, svg);
  points.forEach((p, i) => {
    const inside = p.obs >= p.lo && p.obs <= p.hi;
    el("circle", { cx: x(i), cy: y(p.obs), r: 3.2, class: inside ? "obs-in" : "obs-out" }, svg);
  });
  container.replaceChildren(svg);
}

/** Small multiples: one row per driver group, bars per hour (up = clay, down = sky). */
export function driverStrip(container, strip, names, label) {
  const groups = Object.keys(names);
  const width = 720, rowH = 30, padL = 170, height = groups.length * rowH + 24;
  const n = strip.length;
  const maxAbs = Math.max(5, ...strip.flatMap((s) => groups.map((g) => Math.abs(s[g]))));
  const bw = (width - padL - 8) / n;
  const svg = frame(width, height, label);
  groups.forEach((g, r) => {
    const mid = r * rowH + rowH / 2;
    el("text", { x: padL - 8, y: mid + 4, "text-anchor": "end" }, svg).textContent = names[g];
    el("line", { x1: padL, x2: width - 8, y1: mid, y2: mid, class: "axis" }, svg);
    strip.forEach((s, i) => {
      const v = s[g];
      const h = (Math.abs(v) / maxAbs) * (rowH / 2 - 2);
      el("rect", {
        x: padL + i * bw + 1, width: Math.max(bw - 2, 1),
        y: v >= 0 ? mid - h : mid, height: h,
        class: v >= 0 ? "up" : "down",
      }, svg);
    });
  });
  strip.forEach((s, i) => {
    const d = new Date(s.time);
    if (d.getHours() % 6 === 0) {
      el("text", { x: padL + i * bw, y: height - 6 }, svg).textContent = fmtTime(s.time);
    }
  });
  container.replaceChildren(svg);
}
