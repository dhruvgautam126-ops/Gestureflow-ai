const CACHE_NAME = "gestureflow-ai-v31";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./css/style.css?v=29",
  "./css/brand-additions.css?v=29",
  "./js/three.min.js?v=5",
  "./js/camera_utils.js?v=5",
  "./js/hands.js?v=5",
  "./js/brand-script.js?v=29",
  "./js/audio-engine.js?v=29",
  "./js/jellyfish3d.js?v=29",
  "./js/pet-dog.js?v=29",
  "./js/gesture-engine.js?v=29",
  "./js/hand-tracker.js?v=29",
  "./js/virtual-cursor.js?v=29",
  "./js/desktop-bridge.js?v=29",
  "./js/voice-commands.js?v=29",
  "./js/app.js?v=29",
  "./assets/icon-192.png",
  "./assets/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS).catch(() => {}))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || req.url.includes(":8765")) return;
  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return caches.match(req, { ignoreSearch: true }).then((fuzzy) => {
        if (fuzzy) return fuzzy;
        return fetch(req).catch(() =>
          req.mode === "navigate" ? caches.match("./index.html") : Response.error()
        );
      });
    })
  );
});
