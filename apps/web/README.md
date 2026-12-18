# Recaps Web

Frontend Recaps: Next.js (App Router), TypeScript, Tailwind CSS v4, TanStack Query.
Teks antarmuka mengikuti Bagian 6 Brief Produk; rute mengikuti Bagian 12.1 Brief Teknis
(ditambah `/onboarding` dan `/app/private` untuk mode Privat V3).

## Menjalankan lokal

Prasyarat: Node.js 22, API Recaps berjalan (default `http://localhost:8000`).

```bash
cp .env.example .env.local   # sesuaikan NEXT_PUBLIC_API_BASE bila perlu
npm install
npm run dev                  # http://localhost:3000
```

Semua panggilan API pergi ke `${NEXT_PUBLIC_API_BASE}/api/v1` dengan
`credentials: 'include'` (cookie sesi). Halaman status memeriksa
`${NEXT_PUBLIC_API_BASE}/healthz` dan `/readyz`.

## Skrip

| Skrip | Fungsi |
| --- | --- |
| `npm run dev` | Server pengembangan |
| `npm run build` | Build produksi |
| `npm run start` | Jalankan build produksi (port 3000) |
| `npm run typecheck` | `tsc --noEmit` (strict) |
| `npm run lint` | ESLint (next/core-web-vitals + typescript) |

## Docker

`NEXT_PUBLIC_API_BASE` ditanam saat build, jadi berikan sebagai build arg
dengan URL API yang bisa dijangkau browser pengguna:

```bash
docker build -t recaps-web --build-arg NEXT_PUBLIC_API_BASE=https://recaps.example .
docker run -p 3000:3000 recaps-web
```

## Catatan implementasi

- **Markdown aman**: ringkasan dan jawaban AI dirender parser kecil sendiri
  (`src/lib/markdown.tsx`) sebagai node teks React. Tidak ada
  `dangerouslySetInnerHTML` pada data pengguna/LLM.
- **SSE tanya jawab**: `src/lib/sse.ts` membaca aliran POST dengan fetch
  (EventSource hanya mendukung GET), sesuai Bagian 12.2.
- **Error seragam**: `{error:{code,message,request_id}}` diterjemahkan di satu
  file, `src/lib/errors.ts`.
- **Rekam langsung**: `getDisplayMedia` + `getUserMedia`, AudioWorklet
  `public/pcm-worklet.js` (PCM 16 kHz mono, potongan ~100 ms), WebSocket
  bertiket sekali pakai, reconnect backoff 1/2/4/8 detik maksimal 5 kali
  dengan tiket baru. MediaRecorder merekam paralel sebagai fallback jalur
  batch bila WebSocket gagal total.
- **Mode Privat**: audio + transkrip di IndexedDB, transkripsi Web Speech API
  (`id-ID`) bila tersedia dengan edit manual selalu tersedia, ringkasan/Q&A
  ekstraktif lokal (`src/lib/private.ts`). Pilihan "Jawab AI cloud" hanya
  mengirim potongan teks relevan setelah konfirmasi eksplisit.
- **PWA**: `public/manifest.webmanifest` + `public/sw.js` (cache app shell,
  fallback offline; data `/api/` tidak pernah di-cache).
- **Tema**: terang/gelap dengan strategi class, satu warna aksen (teal), font Inter.
