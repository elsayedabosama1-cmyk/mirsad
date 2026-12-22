const C = 'rm-v49';
const scope = new URL(self.registration.scope);
const rawData = new URL('https://raw.githubusercontent.com/elsayedabosama1-cmyk/mirsad-news/main/data/');
const videoData = new URL('../mersad-command/data/videos.json', scope);
const localData = new URL('data/', scope);

self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(key => /^rm-v\d+$/.test(key) && key !== C).map(key => caches.delete(key)));
  await self.clients.claim();
})()));

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.pathname.endsWith('.json') && (
    url.href.startsWith(localData.href) || url.href.startsWith(rawData.href) ||
    (url.origin === videoData.origin && url.pathname === videoData.pathname)
  )) {
    event.respondWith(networkJSON(request, url));
  } else if (url.href.startsWith(scope.href) && (request.mode === 'navigate' || url.pathname.endsWith('.html'))) {
    // Do not save HTML in Cache Storage or use the browser HTTP cache for it.
    event.respondWith(fetch(request, {cache: 'no-store'}).catch(() => new Response('Offline', {status: 503})));
  }
});

async function networkJSON(request, url) {
  for (const key of ['t', 'v', 'cb']) url.searchParams.delete(key);
  let cache;
  try { cache = await caches.open(C); } catch (_) {}
  try {
    const response = await fetch(request, {cache: 'no-store'});
    if (response.ok) {
      // Raw GitHub can serve JSON as text/plain. Parse before caching or returning it.
      await response.clone().json();
      if (cache) {
        try { await cache.put(url.href, response.clone()); } catch (_) {}
      }
      return response;
    }
  } catch (_) {}
  try {
    const saved = cache && await cache.match(url.href);
    if (saved) return saved;
  } catch (_) {}
  return new Response('{"error":"data_unavailable"}', {
    status: 503, headers: {'Content-Type': 'application/json; charset=utf-8'}
  });
}
