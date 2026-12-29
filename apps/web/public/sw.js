/* Only cache the anonymous shell and public assets. Shared recordings stay in
   memory for at most a minute and require a one-use fragment identifier. */
const VERSION = 'v12';
const SHELL_CACHE = `recaps-shell-${VERSION}`;
const STATIC_CACHE = `recaps-static-${VERSION}`;
const SHELL = [
  '/', '/app', '/app/private', '/app/settings?tab=ai', '/offline.html', '/manifest.webmanifest', '/fonts/figtree/latin.woff2',
  '/images/mira.webp', '/images/bima.webp', '/images/oka.webp', '/images/lila.webp', '/icon.svg', '/icons/icon-192.png', '/icons/icon-512.png',
  '/icons/icon-maskable-512.png', '/apple-touch-icon.png',
];

let shared = null;

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL_CACHE).then((cache) =>
    Promise.allSettled(SHELL.map((url) => cache.add(new Request(url, { credentials: 'omit' })))),
  ));
});

self.addEventListener('activate', (event) => {
  const keep = new Set([SHELL_CACHE, STATIC_CACHE]);
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((key) => key.startsWith('recaps-') && !keep.has(key))
      .map((key) => caches.delete(key))))
    .then(() => self.clients.claim()));
});

self.addEventListener('message', (event) => {
  const { type, id } = event.data || {};
  if (type === 'SKIP_WAITING') self.skipWaiting();
  if (type === 'CLEAR_SHARE') shared = null;
  if (type === 'TAKE_SHARE' && event.ports[0]) {
    const match = shared && shared.id === id && shared.expires > Date.now();
    event.ports[0].postMessage(match ? shared.file : null);
    if (match) shared = null;
  }
});

async function handleShareTarget(request) {
  shared = null;
  try {
    const form = await request.formData();
    const file = form.get('audio');
    if (file instanceof File && file.size > 0 && file.size <= 500_000_000) {
      const id = crypto.randomUUID();
      shared = { id, file, expires: Date.now() + 60000 };
      setTimeout(() => { if (shared?.id === id) shared = null; }, 60000);
      return Response.redirect(new URL('/app/new?share=1#' + id, self.location.origin), 303);
    }
  } catch { /* Offer the file picker if the browser lost the shared file. */ }
  return Response.redirect(new URL('/app/new?share=kosong', self.location.origin), 303);
}

async function publicAsset(request) {
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;
  const res = await fetch(request, { credentials: 'omit' });
  if (res.ok && !res.redirected && !/private|no-store/i.test(res.headers.get('Cache-Control') || '')) {
    await cache.put(request, res.clone()).catch(() => {});
  }
  return res;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.method === 'POST' && url.pathname === '/share-target') {
    event.respondWith(handleShareTarget(request));
    return;
  }
  if (request.method !== 'GET' || request.headers.has('authorization')) return;
  if (url.pathname.startsWith('/api/')) return;
  if (request.mode === 'navigate') {
    const path = url.pathname + url.search;
    event.respondWith(fetch(request).catch(async () => {
      const shell = await caches.open(SHELL_CACHE);
      const fallback = SHELL.includes(path) ? path : url.pathname === '/app/private' ? '/app/private' : null;
      return (fallback && await shell.match(fallback)) || await shell.match('/offline.html') || Response.error();
    }));
    return;
  }
  if (url.search) return;
  if (/^\/(?:_next\/static|images|icons|fonts)\//.test(url.pathname) || SHELL.includes(url.pathname)) {
    event.respondWith(publicAsset(request));
  }
});
