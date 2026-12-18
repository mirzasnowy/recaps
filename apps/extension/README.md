# Recaps Chrome Extension (Manifest V3)

Side panel Recaps di sebelah tab rapat: rekam audio tab (+ mikrofon),
transkrip live, kotak Tanya. Komponen mengikuti brief teknis Bagian 11:
service worker (`src/background.ts`), dokumen offscreen
(`src/offscreen.ts`, memegang MediaStream + AudioContext + WebSocket),
side panel (`sidepanel.html`), halaman opsi (`options.html`).

## Build & pasang (dev)

```bash
cd apps/extension
npm ci            # atau npm install
npm run build     # typecheck + vite build -> dist/
```

Lalu di Chrome: `chrome://extensions` → aktifkan **Developer mode** →
**Load unpacked** → pilih folder `apps/extension/dist`.

## API base & host permission

Manifest memakai placeholder `https://api.recaps.example/*` (brief 11.2).
Untuk domain API asli, build dengan:

```bash
VITE_API_BASE=https://api.domainmu.example npm run build
```

Plugin Vite mengganti host permission API di `dist/manifest.json` dan
menjadikan nilai itu API base bawaan (tetap bisa ditimpa di halaman Opsi).
Catatan: host permission harus cocok dengan API base yang dipakai, kalau
tidak fetch dari extension akan ditolak Chrome.

## Pemakaian

1. Di web Recaps: Pengaturan → **Buat token extension**, salin token.
2. Di extension: klik kanan ikon → Opsi (atau tombol Opsi di side panel),
   tempel token, klik **Beri izin mikrofon**, Simpan.
3. Buka tab rapat (Meet / Zoom web / Teams web), klik ikon Recaps untuk
   membuka side panel, tekan **Rekam**. Pastikan semua peserta tahu
   rapat direkam.
4. Deteksi rapat menampilkan badge `REC?` dan toast di side panel
   (Rekam / Abaikan / Jangan tanya lagi di situs ini). Auto-start hanya
   bila diaktifkan per domain di Opsi; banner rekaman tidak bisa
   disembunyikan.

Batasan jujur: extension tidak bisa merekam aplikasi desktop Zoom/Teams
native; pakai versi web-nya.

## Kontrak API yang dipakai

- `Authorization: Bearer <token>` di semua request.
- `POST /api/v1/meetings` `{title, source:"live", language:"auto", use_kb:true}`
- `POST /api/v1/live/ws-ticket` `{meeting_id}` → `{ticket, ws_url}`
- WebSocket (brief 10.1): pesan `start` JSON, biner PCM s16le 16 kHz mono
  ~100 ms, kontrol `pause`/`resume`/`stop`/`ping`; terima
  `ready`/`partial`/`final`/`warning`/`error`/`closed`.
- `POST /api/v1/meetings/{id}/ask` → SSE (`token`/`citations`/`done`/`error`).

Ikon dihasilkan `scripts/make-icons.py` (stdlib Python) ke
`public/icons/` dan tercopy ke `dist/icons/` saat build.
