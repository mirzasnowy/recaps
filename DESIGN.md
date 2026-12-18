# Design System — Recaps

Hasil `/impeccable document` ringkas dari kode nyata di `apps/web`
(19 Des 2026), dipoles dengan Impeccable (anti-slop) + UI/UX Pro Max.
Brief produk menang atas saran skill: font Inter dan satu aksen teal
dipertahankan; saran Plus Jakarta Sans dan aksen oranye dari pencarian
UI/UX Pro Max tidak dipakai.

## Mode permukaan

- Landing: **Persuade** — satu CTA utama ("Coba gratis"), bukti berupa
  mockup transkrip+Q&A datar (bukan kartu-dalam-kartu, bukan gradien).
- Aplikasi (`/app/*`): **Operate** — scanability, bottom nav mobile
  5 item, status dan kuota selalu terlihat.
- Legal/status: **Read** — measure sempit, hierarki heading jelas.

## Token warna (CSS variables di `globals.css`)

| Token | Terang | Gelap | Pakai |
| --- | --- | --- | --- |
| `--brand` | `#0f766e` (teal-700) | `#2dd4bf` | aksi utama, tautan aktif |
| `--brand-strong` | `#115e59` | `#5eead4` | hover/aktif |
| `--brand-soft` | `#f0fdfa` | `#042f2e` | latar aksen lembut |
| `--surface` | `#ffffff` | `#09090b` | latar halaman |
| `--surface-muted` | `#fafafa` | `#18181b` | panel sekunder |
| `--ink` | `#18181b` | `#fafafa` | teks utama |
| `--ink-muted` | `#52525b` | `#d4d4d8` | teks sekunder |
| `--line` | `#e4e4e7` | `#27272a` | border/pembagi |
| `--ring` | `#0d9488` | `#2dd4bf` | focus ring 2px + offset 2px |

Kontras: teks utama dan muted ≥ 4.5:1 di kedua tema (zinc-600 di atas
putih ≈ 7:1; zinc-300 di atas zinc-950 ≈ 12:1; putih di atas teal-700
≈ 5.5:1). Teks abu tidak pernah ditaruh di atas permukaan berwarna —
di panel teal dipakai zinc-700/teal-900 (terang) dan zinc-200/teal-100
(gelap). Semantik status: merah (rekam/error), amber (peringatan),
emerald (sukses) hanya untuk status, bukan dekorasi.

## Tipografi

Inter (dari brief), satu keluarga. Skala: h1 landing 36→48px bold
tracking-tight; h1 aplikasi 24px semibold; h2 16–20px semibold;
body 14–16px leading-relaxed; caption 12px. Input 16px di mobile
(mencegah zoom iOS), 14px di ≥sm. Timestamp/timer `tabular-nums`.
Measure teks panjang maks ~65ch (`max-w-3xl`).

## Spacing, radius, elevasi

Rhythm 4/8px (gap-2/3/4/5/6, p-4/5/6/8). Radius per kelas komponen,
bukan seragam: kontrol `rounded-lg` (8px), kartu/panel `rounded-xl`
(12px), badge/pill `rounded-full`. Shadow hanya offset+blur lembut
pada kartu dan toast; tidak ada halo berwarna, tidak ada glass
dekoratif (blur hanya pada header/bottom-nav sticky agar konten di
bawahnya tetap terbaca).

## Komponen (`src/components/ui.tsx`, `chrome.tsx`, `pwa.tsx`)

- Tombol primer/sekunder/danger: min-height 44px, state
  hover/active/disabled/focus-visible lengkap, transisi warna 150ms.
- Input: min-height 44px, label selalu terlihat (bukan placeholder-only).
- Switch: area sentuh 44×44px, track 24px via `::before`.
- Kartu `cardCls`, Alert, Badge, EmptyState (dashed), ErrorState
  dengan tombol Coba lagi, Skeleton tanpa layout shift, ConfirmDialog
  (Escape, fokus awal, bottom-sheet di mobile).
- Ikon: SVG authored satu gaya stroke 1.8–2px (bottom nav, tema,
  logo). Tidak ada emoji/glyph unicode sebagai ikon.
- Bottom nav mobile (≤5: Rapat, Rekam, Upload, Privat, Pengaturan),
  target ≥56px, `aria-current`, safe-area inset bawah; header
  safe-area atas; konten diberi padding-bottom agar tidak tertutup.
- PWA: `InstallPrompt` (beforeinstallprompt + instruksi iOS, cooldown
  dismiss 14 hari, sembunyi bila standalone), toast versi baru dari
  service worker, indikator offline dengan tautan mode Privat.

## Motion

Satu momen: titik rekam berkedip. Transisi kontrol 150–200ms
ease-out warna/opacity saja. `prefers-reduced-motion` mematikan
animasi dan smooth-scroll tanpa menghilangkan perubahan state.

## Anti-pattern yang dihindari (audit Impeccable)

- Gradien generik / teks gradien — tidak ada.
- Kartu-dalam-kartu (mockup landing) — diganti panel datar berpembagi.
- Grid kartu ikon+judul+teks seragam (fitur landing) — diganti kolom
  bergaris atas; langkah cara-kerja tanpa kotak latar seragam.
- Radius 2xl/3xl di semua permukaan — diturunkan ke skala di atas.
- Kicker/eyebrow di atas heading — tidak ada.
- Target sentuh <44px (tombol lama ~36px, switch 24px) — dinaikkan.
- Teks zinc-500 kecil untuk info penting — dinaikkan ke zinc-600.
- Metrik/testimoni karangan — tidak ada; angka kuota dari brief/API.

## PWA

Manifest installable (ikon PNG 192/512 + maskable 512 + apple 180,
shortcuts Rekam/Upload/Privat, share_target audio), service worker
network-first untuk navigasi, cache-first aset hashed, SWR gambar,
API tidak pernah di-cache, update terkendali via toast. Detail dan
batas jujurnya ada di README web.
