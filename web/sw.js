const CACHE_NAME = "gestureflow-ai-v11";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./css/style.css?v=11",
  "./css/brand-additions.css?v=11",
  "./js/three.min.js?v=5",
  "./js/camera_utils.js?v=5",
  "./js/hands.js?v=5",
  "./js/brand-script.js?v=11",
  "./js/audio-engine.js?v=11",
  "./js/jellyfish3d.js?v=11",
  "./js/pet-dog.js?v=11",
  "./js/gesture-engine.js?v=11",
  "./js/hand-tracker.js?v=11",
  "./js/virtual-cursor.js?v=11",
  "./js/desktop-bridge.js?v=11",
  "./js/voice-commands.js?v=11",
  "./js/app.js?v=11",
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
    caches.match(req).then((cached) => cached || fetch(req).catch(() => caches.match("./index.html")))
  );
});
