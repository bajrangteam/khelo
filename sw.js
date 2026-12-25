// ---------------------------------------------------------------------------
// Khelo - keep the big downloads
//
// Every game page pulls Pyodide from a CDN: pyodide.asm.wasm is 2.9 MB and
// python_stdlib.zip 2.2 MB. On a slow phone that is 5 to 15 seconds of waiting
// every single visit. These files never change (the URL carries the version),
// so they are safe to keep on the device after the first load.
//
// Only the two CDN hosts are cached. Everything else - the site's own pages,
// Firebase, anything with a token in it - is left alone and goes to the
// network exactly as before.
// ---------------------------------------------------------------------------
const CACHE = "khelo-cdn-v1";
const HOSTS = [
  "cdn.jsdelivr.net",     // pyodide, three.js, planck
  "www.gstatic.com",      // firebase sdk
];

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  let url;
  try { url = new URL(req.url); } catch (_) { return; }
  if (HOSTS.indexOf(url.host) === -1) return;

  e.respondWith(
    caches.match(req).then((hit) => {
      if (hit) return hit;                       // already on the device
      return fetch(req).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
        }
        return res;
      }).catch(() => hit || Response.error());
    })
  );
});
