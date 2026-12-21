const CACHE_NAME = 'jusoor-pwa-v14';
const APP_SHELL = ['./', './index.html', './manifest.json', './icon.svg', './assets/js/portal-v2.js', './assets/js/office-assistant.js', './assets/jusoor-office-assistant.css', './assets/app.css', './assets/marib-identity.css', './assets/energy-dome.css', './assets/jusoor-office-theme.css', './assets/jusoor-motion-experience.css?v=3', './assets/app.js', './assets/tailwind-config.js', './assets/js/core.js', './assets/js/theme.js', './assets/js/navigation.js', './assets/js/sync.js'];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(APP_SHELL)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', event => {
  const url = event.request.url || '';
  if (event.request.method !== 'GET' || url.includes('supabase.co') || url.includes('telegram.org')) {
    return;
  }
  event.respondWith(
    fetch(event.request)
      .then(resp => {
        if (resp && resp.ok && url.startsWith(self.location.origin)) {
          const copy = resp.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(event.request, copy)).catch(() => {});
        }
        return resp;
      })
      .catch(() => caches.match(event.request).then(cached => cached || caches.match('./index.html')))
  );
});
