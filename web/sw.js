// Service worker: cache the app shell; forecasts fall back to the last saved copy in the page.
const VERSION = "vayuwise-v2";
const SHELL = [
  "./", "index.html", "css/app.css", "js/app.js", "js/api.js", "js/chart.js", "js/i18n.js", "js/share.js", "js/speech.js",
  "locales/en.json", "locales/hi.json", "locales/mr.json", "manifest.webmanifest", "icons/icon.svg",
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
  if (url.pathname.startsWith("/api/")) {
    // Network first for GET APIs (cities, track record), cached copy when offline.
    event.respondWith(
      fetch(event.request).then((res) => {
        const copy = res.clone();
        if (res.ok) caches.open(VERSION).then((c) => c.put(event.request, copy));
        return res;
      }).catch(() => caches.match(event.request)),
    );
    return;
  }
  // Stale-while-revalidate for the shell.
  event.respondWith(
    caches.match(event.request).then((cached) => {
      const network = fetch(event.request).then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(VERSION).then((c) => c.put(event.request, copy)); }
        return res;
      }).catch(() => cached);
      return cached || network;
    }),
  );
});
