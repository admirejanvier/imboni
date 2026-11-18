/*
 * Imboni service worker.
 * Caches ONLY the application shell (pages' HTML/JS/CSS and icons) so the
 * citizen portal opens offline. API responses, which contain personal data,
 * are never cached: they always go to the network.
 */
const CACHE = "imboni-shell-v1";
const SHELL = ["/portal", "/portal/requests", "/portal/cases", "/offline", "/icon.svg", "/manifest.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/admin")) return; // never cache data

  if (url.pathname.startsWith("/_next/static/")) {
    // Immutable build assets: cache first.
    event.respondWith(
      caches.match(event.request).then((hit) => hit || fetch(event.request).then((res) => {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(event.request, copy));
        return res;
      })),
    );
    return;
  }

  if (event.request.mode === "navigate") {
    // Pages: network first, fall back to the cached shell, then the offline page.
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(event.request, copy));
          return res;
        })
        .catch(() => caches.match(event.request).then((hit) => hit || caches.match("/offline"))),
    );
  }
});
