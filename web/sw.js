// Service worker: network first for everything, so visitors always get the current site; the cache
// is only a fallback when offline. Old caches are deleted on activation.
const VERSION = "vayuwise-v3";
const SHELL = [
  "./", "index.html", "css/app.css?v=3", "js/app.js?v=3", "js/api.js?v=3", "js/chart.js?v=3",
  "js/i18n.js?v=3", "js/share.js?v=3", "js/speech.js?v=3",
  "locales/en.json?v=3", "locales/hi.json?v=3", "locales/mr.json?v=3", "manifest.webmanifest", "icons/icon.svg",
  "fonts/inter-latin-400-normal.woff2", "fonts/inter-latin-600-normal.woff2", "fonts/fraunces-latin-600-normal.woff2",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  event.respondWith(
    fetch(event.request).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open(VERSION).then((c) => c.put(event.request, copy)); }
      return res;
    }).catch(() => caches.match(event.request)),
  );
});
