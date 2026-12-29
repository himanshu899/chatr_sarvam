// Opens the app from the phone, so it starts at once and works without internet.
const APP = "app-14";
const VOICE = "voice-1";
const FILES = ["/", "/style.css", "/app.js", "/core.js", "/teacher.js", "/learner.js", "/home.js", "/tour.js", "/check.js", "/text.js", "/db.js", "/draw.js", "/camera.js", "/sound.js", "/baloo.woff2",
  "/manifest.webmanifest", "/icon-192.png"];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(APP).then((cache) => cache.addAll(FILES.map((file) => new Request(file, { cache: "reload" })))));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (![APP, VOICE].includes(name)) await caches.delete(name);
    await self.clients.claim();
  })());
});

async function savedFirst(request, name) {
  const cache = await caches.open(name);
  const saved = await cache.match(request.url);
  if (saved) return saved;
  const response = await fetch(request.url);
  if (response.ok) await cache.put(request.url, response.clone());
  return response;
}

// Show the saved copy now, and fetch a newer one for next time.
async function savedThenFresh(event) {
  const cache = await caches.open(APP);
  const saved = await cache.match(event.request, { ignoreSearch: true });
  const fresh = fetch(event.request, { cache: "no-cache" }).then(async (response) => {
    if (response.ok) await cache.put(event.request, response.clone());
    return response;
  });
  if (!saved) return fresh;
  event.waitUntil(fresh.catch(() => {}));
  return saved;
}

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin) return;
  // A sound player asks for part of a file, which a saved copy cannot give, so the whole recording is sent.
  if (url.pathname === "/api/voice") event.respondWith(savedFirst(event.request, VOICE));
  else if (!url.pathname.startsWith("/api/") && url.pathname !== "/demo.mp4") event.respondWith(savedThenFresh(event));
});
