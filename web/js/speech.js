// Read-aloud with a real stop: toggle, pause/resume, chunked text (avoids Chrome's cut-off on
// long utterances), voice matched to the page language, and cancel on navigation or page hide.

let chunks = [];
let state = "idle"; // idle | speaking | paused
let onChange = () => {};

export function speechSupported() { return "speechSynthesis" in window; }

export function onSpeechChange(fn) { onChange = fn; }

export function speechState() { return state; }

function setState(next) { state = next; onChange(state); }

function split(text, max = 180) {
  const parts = text.replace(/\s+/g, " ").split(/(?<=[.!?।])\s+/);
  const out = [];
  for (const p of parts) {
    if (p.length <= max) { if (p.trim()) out.push(p); continue; }
    let rest = p;
    while (rest.length > max) {
      const cut = rest.lastIndexOf(" ", max) > 40 ? rest.lastIndexOf(" ", max) : max;
      out.push(rest.slice(0, cut));
      rest = rest.slice(cut).trim();
    }
    if (rest) out.push(rest);
  }
  return out;
}

function pickVoice(lang) {
  const voices = window.speechSynthesis.getVoices();
  const base = lang.split("-")[0];
  return voices.find((v) => v.lang === lang)
    || voices.find((v) => v.lang?.startsWith(base))
    || (base === "mr" ? voices.find((v) => v.lang?.startsWith("hi")) : undefined)
    || null;
}

function speakNext(lang) {
  if (state !== "speaking") return;
  const text = chunks.shift();
  if (!text) { setState("idle"); return; }
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  const voice = pickVoice(lang);
  if (voice) u.voice = voice;
  u.onend = () => speakNext(lang);
  u.onerror = () => { if (state !== "idle") stopSpeech(); };
  window.speechSynthesis.speak(u);
}

export function startSpeech(text, lang) {
  if (!speechSupported()) return false;
  window.speechSynthesis.cancel();
  chunks = split(text);
  setState("speaking");
  speakNext(lang);
  return true;
}

export function stopSpeech() {
  if (!speechSupported()) return;
  chunks = [];
  window.speechSynthesis.cancel();
  if (state !== "idle") setState("idle");
}

export function togglePause() {
  if (state === "speaking") { window.speechSynthesis.pause(); setState("paused"); }
  else if (state === "paused") { window.speechSynthesis.resume(); setState("speaking"); }
}

window.addEventListener("pagehide", stopSpeech);
document.addEventListener("visibilitychange", () => { if (document.hidden) stopSpeech(); });
