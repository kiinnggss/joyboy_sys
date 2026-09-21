// static/sw.js
const CACHE_NAME = "antigravity-pwa-v1";
const ASSETS = [
  "/",
  "/index.html",
  "/style.css",
  "/app.js",
  "/manifest.json",
  "/icon-192.png"
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS))
  );
});

self.addEventListener("fetch", (e) => {
  if (e.request.url.includes("/api/")) {
    return; // Pass API calls through to network
  }
  e.respondWith(
    fetch(e.request).catch(() => caches.match(e.request))
  );
});
