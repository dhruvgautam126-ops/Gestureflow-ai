const CACHE_NAME = "gestureflow-ai-v36";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./css/style.css?v=31",
  "./css/brand-additions.css?v=31",
  "./js/three.min.js?v=5",
  "./js/camera_utils.js?v=5",
  "./js/hands.js?v=5",
  "./js/brand-script.js?v=32",
  "./js/audio-engine.js?v=32",
  "./js/jellyfish3d.js?v=32",
  "./js/pet-dog.js?v=32",
  "./js/gesture-engine.js?v=32",
  "./js/hand-tracker.js?v=32",
  "./js/virtual-cursor.js?v=32",
  "./js/desktop-bridge.js?v=32",
  "./js/voice-commands.js?v=32",
  "./js/app.js?v=32",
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
