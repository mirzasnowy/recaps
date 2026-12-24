/* Service worker Recaps (PWA).
   - Navigasi: network-first, fallback cache halaman lalu /offline.html.
   - Aset hashed /_next/static: cache-first (immutable).
   - Gambar & ikon: stale-while-revalidate.
   - API (/api/) dan request non-GET: TIDAK pernah di-cache (data pribadi),
     kecuali POST /share-target yang disimpan sekali ke cache khusus lalu
     diambil halaman Upload dan dihapus.
   Update: SW baru menunggu; halaman menampilkan toast dan mengirim
   pesan SKIP_WAITING saat pengguna memilih muat ulang. */
const VERSION = 'v11';
const SHELL_CACHE = `recaps-shell-${VERSION}`;
const STATIC_CACHE = `recaps-static-${VERSION}`;
const IMAGE_CACHE = `recaps-images-${VERSION}`;
const SHARE_CACHE = 'recaps-share';
const SHARE_KEY = '/shared-audio';
const SHELL = [
  '/', '/app', '/app/private', '/app/settings?tab=ai', '/offline.html', '/manifest.webmanifest', '/fonts/figtree/latin.woff2',
  '/images/mira.webp', '/images/bima.webp', '/images/oka.webp', '/images/lila.webp', '/icon.svg', '/icons/icon-192.png', '/icons/icon-512.png',
  '/icons/icon-maskable-512.png', '/apple-touch-icon.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) =>
      // Satu aset gagal tidak boleh menggagalkan install keseluruhan.
      Promise.allSettled(SHELL.map((url) => cache.add(url))),
    ),
  );
});

self.addEventListener('activate', (event) => {
  const keep = new Set([SHELL_CACHE, STATIC_CACHE, IMAGE_CACHE, SHARE_CACHE]);
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('recaps-') && !keep.has(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting();
});

async function handleShareTarget(request) {
  try {
    const form = await request.formData();
    const file = form.get('audio');
    if (file && typeof file !== 'string' && file.size > 0) {
      const cache = await caches.open(SHARE_CACHE);
      await cache.put(SHARE_KEY, new Response(file, {
        headers: {
          'Content-Type': file.type || 'application/octet-stream',
          'X-Recaps-Filename': encodeURIComponent(file.name || 'rekaman-bagikan.webm'),
        },
      }));
      return Response.redirect('/app/new?share=1', 303);
    }
  } catch { /* jatuh ke redirect tanpa file */ }
  return Response.redirect('/app/new?share=kosong', 303);
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.method === 'POST' && url.pathname === '/share-target') {
    event.respondWith(handleShareTarget(request));
    return;
  }
  if (request.method !== 'GET') return;
  if (url.pathname.startsWith('/whisper-core/') || url.pathname === '/whisper-worker.mjs') return;
  if (url.pathname.startsWith('/api/')) return; // data pribadi: selalu jaringan
  if (url.searchParams.has('token') || url.searchParams.has('reset_token') ||
      url.searchParams.has('verify_token')) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(SHELL_CACHE).then((cache) => cache.put(request, copy));
          }
          return res;
        })
        .catch(async () =>
          (await caches.match(request, { ignoreSearch: true })) ||
          (await caches.match('/offline.html')) ||
          Response.error()),
    );
    return;
  }

  if (url.pathname.startsWith('/_next/static/')) {
    event.respondWith(
      caches.match(request).then((cached) =>
        cached ||
        fetch(request).then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(STATIC_CACHE).then((cache) => cache.put(request, copy));
          }
          return res;
        }).catch(() => Response.error())),
    );
    return;
  }

  if (request.destination === 'image' || /\.(?:png|svg|ico|webp|avif)$/.test(url.pathname)) {
    event.respondWith(
      caches.open(IMAGE_CACHE).then(async (cache) => {
        const cached = await cache.match(request);
        const network = fetch(request)
          .then((res) => { if (res.ok) cache.put(request, res.clone()); return res; })
          .catch(() => cached || Response.error());
        return cached || network;
      }),
    );
    return;
  }

  // Sisanya (font, worklet, manifest): stale-while-revalidate ringan.
  event.respondWith(
    caches.match(request).then((cached) => {
      const network = fetch(request)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(SHELL_CACHE).then((cache) => cache.put(request, copy));
          }
          return res;
        })
        .catch(() => cached || Response.error());
      return cached || network;
    }),
  );
});
