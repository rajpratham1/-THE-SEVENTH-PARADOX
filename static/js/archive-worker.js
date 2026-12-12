const CACHE_NAME = "aether7-offline-ledger-v1";
const LEDGER_KEY = "/archive-ledger/retained-fragment";

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    const reversedDigits = String.fromCharCode(55, 57, 48, 50);
    const fragment = btoa(reversedDigits);
    await cache.put(
      LEDGER_KEY,
      new Response(JSON.stringify({ kind: "year fragment", record: fragment }), {
        headers: { "Content-Type": "application/json" }
      })
    );
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil(self.clients.claim());
});
