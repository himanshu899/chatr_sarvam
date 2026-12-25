// Lets the app open without internet. The network always comes first, so nobody is stuck on an old copy.
const APP = "app-2";
const PEOPLE = "people-1"; // one teacher's class; the page clears it when they sign out
const VOICE = "voice-1";
const FILES = ["/", "/style.css", "/app.js", "/text.js", "/queue.js", "/manifest.webmanifest", "/icon-192.png"];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(APP).then((cache) => cache.addAll(FILES)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (![APP, PEOPLE, VOICE].includes(name)) await caches.delete(name);
    await self.clients.claim();
  })());
});

async function networkFirst(request, name) {
  const cache = await caches.open(name);
  try {
    const response = await fetch(request);
    if (response.ok) await cache.put(request, response.clone());
    return response;
  } catch (error) {
    const saved = await cache.match(request);
    if (saved) return saved;
    throw error;
  }
}

async function voiceFirstSaved(request) {
  const cache = await caches.open(VOICE);
  const saved = await cache.match(request.url);
  if (saved) return saved;
  const response = await fetch(request.url);
  if (response.ok) await cache.put(request.url, response.clone());
  return response;
}

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname === "/api/voice") event.respondWith(voiceFirstSaved(event.request));
  else if (!url.pathname.startsWith("/api/")) event.respondWith(networkFirst(event.request, APP));
  // Children's lists and progress are kept for offline use; their homework photos are not.
  else if (["/api/me", "/api/progress"].includes(url.pathname) || url.pathname.startsWith("/api/students")) {
    event.respondWith(networkFirst(event.request, PEOPLE));
  }
});
