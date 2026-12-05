// Client-side sharing: .ics calendar export of clear hours and a PNG share card.

function icsDate(iso) {
  // Naive IST timestamps -> floating local time with an explicit IST zone.
  return iso.replaceAll("-", "").replaceAll(":", "").slice(0, 15);
}

function icsEscape(s) {
  return String(s).replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\n/g, "\\n");
}

function save(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadIcs(state, t) {
  const f = state.forecast;
  const events = [];
  const stamp = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const add = (start, end, title, desc, uid) => events.push([
    "BEGIN:VEVENT", `UID:${uid}@vayuwise`, `DTSTAMP:${stamp}`,
    `DTSTART;TZID=Asia/Kolkata:${icsDate(start)}`, `DTEND;TZID=Asia/Kolkata:${icsDate(end)}`,
    `SUMMARY:${icsEscape(title)}`, `DESCRIPTION:${icsEscape(desc)}`, "END:VEVENT",
  ].join("\r\n"));
  if (f?.clear_hour) {
    const c = f.clear_hour;
    add(c.best.start, c.best.end, t("ics.title", "", { activity: t("activity." + c.activity) }),
      t("ics.desc", "", { aqi: Math.round(c.best.mean_aqi) }), `clear-${c.best.start}`);
  }
  for (const s of state.plan?.suggestions || []) {
    const end = new Date(new Date(s.to_start).getTime() + 3600e3);
    const pad = (n) => String(n).padStart(2, "0");
    const endIso = `${end.getFullYear()}-${pad(end.getMonth() + 1)}-${pad(end.getDate())}T${pad(end.getHours())}:${pad(end.getMinutes())}:00`;
    add(s.to_start, endIso, t("ics.title", "", { activity: t("activity." + s.activity) }),
      t("ics.desc", "", { aqi: "-" }), `plan-${s.index}-${s.to_start}`);
  }
  const body = [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Vayuwise//Clear Hours//EN", "CALSCALE:GREGORIAN",
    "BEGIN:VTIMEZONE", "TZID:Asia/Kolkata", "BEGIN:STANDARD", "DTSTART:19700101T000000",
    "TZOFFSETFROM:+0530", "TZOFFSETTO:+0530", "TZNAME:IST", "END:STANDARD", "END:VTIMEZONE",
    ...events, "END:VCALENDAR", "",
  ].join("\r\n");
  save(new Blob([body], { type: "text/calendar" }), "vayuwise-clear-hours.ics");
}

export async function shareCard(state, t, city) {
  const p = state.plan;
  if (!p) return;
  const canvas = document.createElement("canvas");
  canvas.width = 1080; canvas.height = 1080;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#F6F3EC"; ctx.fillRect(0, 0, 1080, 1080);
  ctx.fillStyle = "#3E6B4F"; ctx.fillRect(0, 0, 1080, 140);
  drawLogo(ctx, 100, 70, 44);
  ctx.fillStyle = "#FFFFFF"; ctx.font = "600 64px Fraunces, Georgia, serif";
  ctx.fillText("Vayuwise", 165, 95);
  ctx.fillStyle = "#1F2A24"; ctx.font = "600 56px Fraunces, Georgia, serif";
  ctx.fillText(t("share.title"), 60, 240);
  ctx.font = "400 36px Inter, 'Noto Sans Devanagari', sans-serif";
  const line = t("share.line", "", { city, before: Math.round(p.before_pct.mid), after: Math.round(p.after_pct.mid) });
  wrap(ctx, line, 60, 320, 960, 50);
  const bar = (y, pct, color, label) => {
    const w = Math.min(960, (pct / Math.max(200, p.before_pct.mid * 1.1)) * 960);
    ctx.fillStyle = "#E3DED2"; ctx.fillRect(60, y, 960, 60);
    ctx.fillStyle = color; ctx.fillRect(60, y, w, 60);
    ctx.fillStyle = "#1F2A24"; ctx.font = "600 34px Inter, sans-serif";
    ctx.fillText(`${label}: ${Math.round(pct)}%`, 60, y - 16);
  };
  bar(620, p.before_pct.mid, "#B5653A", t("budget.before"));
  bar(780, p.after_pct.mid, "#3E6B4F", t("budget.after"));
  ctx.fillStyle = "#4B5A51"; ctx.font = "400 26px Inter, sans-serif";
  wrap(ctx, t("share.ref"), 60, 920, 960, 34);
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  const file = new File([blob], "vayuwise-shwaas-budget.png", { type: "image/png" });
  if (navigator.canShare?.({ files: [file] })) {
    try { await navigator.share({ files: [file], title: t("share.title") }); return; } catch { /* fall back to download */ }
  }
  save(blob, file.name);
  document.querySelector("#status").textContent = t("share.saved");
}

function wrap(ctx, text, x, y, maxW, lineH) {
  let lineText = "";
  for (const word of text.split(" ")) {
    const test = lineText ? `${lineText} ${word}` : word;
    if (ctx.measureText(test).width > maxW && lineText) {
      ctx.fillText(lineText, x, y); y += lineH; lineText = word;
    } else lineText = test;
  }
  if (lineText) ctx.fillText(lineText, x, y);
}

/** The Vayuwise mark: a disc in the six CPCB category colours with a breeze line. */
function drawLogo(ctx, cx, cy, r) {
  const cats = ["#8A2F3C", "#C4553F", "#D98E3F", "#D8B94A", "#9DB35B", "#4F8F5B"];
  ctx.save();
  ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.clip();
  cats.forEach((c, i) => { ctx.fillStyle = c; ctx.fillRect(cx - r, cy - r + (i * 2 * r) / 6, 2 * r, (2 * r) / 6 + 1); });
  ctx.restore();
  const s = r / 28; // logo is drawn on a 64-unit grid with radius 28, centred at 32
  const X = (v) => cx + (v - 32) * s;
  const Y = (v) => cy + (v - 32) * s;
  ctx.strokeStyle = "#F6F3EC"; ctx.lineWidth = 4.2 * s; ctx.lineCap = "round";
  ctx.beginPath(); ctx.moveTo(X(6), Y(34));
  ctx.bezierCurveTo(X(14), Y(27), X(22), Y(39), X(32), Y(32));
  ctx.bezierCurveTo(X(42), Y(25), X(48), Y(25), X(58), Y(30));
  ctx.stroke();
  ctx.strokeStyle = "#F6F3EC"; ctx.lineWidth = 2.5 * s;
  ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
}
