const GOAGENDY_OFFLINE_CACHE = "goagendy-offline-v20260326-1";
const GOAGENDY_OFFLINE_URL = "/offline";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(GOAGENDY_OFFLINE_CACHE)
      .then((cache) => cache.add(new Request(GOAGENDY_OFFLINE_URL, { cache: "reload" })))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys
          .filter((key) => key.startsWith("goagendy-offline-") && key !== GOAGENDY_OFFLINE_CACHE)
          .map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.mode !== "navigate") return;

  event.respondWith(
    fetch(event.request).catch(async () => {
      const cache = await caches.open(GOAGENDY_OFFLINE_CACHE);
      const cached = await cache.match(GOAGENDY_OFFLINE_URL);
      return cached || Response.redirect(GOAGENDY_OFFLINE_URL, 302);
    })
  );
});
