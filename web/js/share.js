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

export async function shareCard(state, t) {
  const p = state.plan;
  const f = state.forecast;
  if (!p || !f) return;
  const canvas = document.createElement("canvas");
  canvas.width = 1080; canvas.height = 1080;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#F6F3EC"; ctx.fillRect(0, 0, 1080, 1080);
  ctx.fillStyle = "#3E6B4F"; ctx.fillRect(0, 0, 1080, 140);
  ctx.fillStyle = "#FFFFFF"; ctx.font = "600 64px Fraunces, Georgia, serif";
  ctx.fillText("Vayuwise", 60, 95);
  ctx.fillStyle = "#1F2A24"; ctx.font = "600 56px Fraunces, Georgia, serif";
  ctx.fillText(t("share.title"), 60, 240);
  ctx.font = "400 36px Inter, 'Noto Sans Devanagari', sans-serif";
  const line = t("share.line", "", { city: f.city_name, before: Math.round(p.before_pct.mid), after: Math.round(p.after_pct.mid) });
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
  wrap(ctx, t("budget.ref"), 60, 920, 960, 34);
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  const file = new File([blob], "vayuwise-saans-budget.png", { type: "image/png" });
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
