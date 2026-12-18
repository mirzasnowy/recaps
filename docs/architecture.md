# Arsitektur Recaps

Ringkasan keputusan teknis dari brief teknis. Bila dokumen ini dan
brief berbeda, brief + ADR terbaru yang menang.

## Diagram

```
Browser / Extension
   | (1) HTTPS REST + SSE                 | (2) WebSocket audio (real-time)
   v                                      v
+------------------- Caddy (HTTPS, reverse proxy) -------------------+
   | /api/*                               | /ws/*
   v                                      v
 API (FastAPI)  <--- Redis (queue, tiket WS, rate limit) --->  Stream service (FastAPI, WebSocket)
   |   \                                                           |
   |    \--> Worker (RQ): transkripsi batch, embedding, ringkasan   |
   v                                                               v
 Postgres + pgvector            Object storage (MinIO dev / R2 prod): file audio
   |
   +--> LLM provider (API HTTPS), dipanggil oleh API (tanya jawab) dan Worker (ringkasan)
```

Kenapa stream service dipisah dari API: inferensi ASR memakai CPU
berat dan lama. Jika berbagi proses dengan API, request biasa (login,
daftar rapat) ikut lambat. Dengan proses terpisah, beban ASR dibatasi
(`MAX_LIVE_SESSIONS`) dan dimonitor sendiri.

## Alur batch (upload)

1. Browser minta izin upload ke API (`POST /meetings/{id}/upload-url`).
2. API membuat record meeting + presigned PUT (kunci objek dibuat
   server: `u/{user_id}/m/{meeting_id}/original`).
3. Browser mengunggah file langsung ke object storage (bucket perlu
   CORS untuk origin web — jebakan klasik brief 9.1).
4. Browser memanggil `complete-upload`; API HEAD objek, validasi
   ukuran/tipe, memasukkan job ke Redis.
5. Worker: ffmpeg ke wav 16 kHz mono → cek kuota (reserve-then-settle)
   → ASR → segmen → chunk → embedding → ringkasan + action items →
   catat usage → status `done`. Job idempotent, retry RQ
   `Retry(max=2, interval=[30, 120])`, watchdog menandai `failed`
   rapat yang menggantung.
6. Browser memantau status (polling/SSE).

## Alur real-time

1. Klien (web/extension) membuat rapat `source=live`, meminta tiket WS
   sekali pakai (`POST /live/ws-ticket`, TTL 30 detik di Redis).
2. Klien membuka WebSocket ke stream service dengan tiket; server
   GETDEL tiket, cek Origin, kuota, dan batas sesi serentak.
3. Klien mengirim PCM s16le 16 kHz mono ~100 ms/frame (AudioWorklet;
   bukan MediaRecorder — potongan webm tidak bisa didekode sendiri).
4. Server: VAD + ASR (strategi B Whisper+VAD dulu, ukur, baru strategi
   A streaming asli bila perlu — brief 10.4), kirim `partial`/`final`,
   simpan segmen bertahap, backpressure dengan warning `asr_lagging`.
5. Saat stop/putus: proses sisa audio, catat usage, enqueue
   `finalize_live_meeting` (chunk, embedding, ringkasan).
6. Tanya live: konteks = transkrip menit terakhir + retrieval KB,
   jawaban LLM di-stream lewat SSE; target token pertama < 3 detik
   (hipotesis, diukur p50/p95 per tahap).

Protokol WS lengkap: brief teknis 10.1. Extension: Bagian 11
(service worker + dokumen offscreen + side panel; audio tab wajib
diteruskan ke `ctx.destination` agar tidak senyap).

## Data & isolasi

- Postgres 16 + pgvector: data biasa dan vektor satu sistem. Semua
  tabel pengguna punya `user_id`; setiap query memfilter dengannya;
  data milik orang lain dijawab 404. Tes isolasi wajib di CI.
- Segmen (ucapan, untuk ditampilkan) dipisah dari chunk (jendela
  150–300 kata, untuk pencarian). Embedding e5-small 384 dimensi,
  awalan `query:`/`passage:`, vektor dinormalisasi.
- Penghapusan: objek storage dihapus dulu, baru baris DB (menghindari
  audio yatim). Audio tidak di-backup (ADR 005); retensi default hapus
  audio setelah transkrip jadi.
- Secret hanya di environment variable; token sesi/API disimpan
  sebagai hash SHA-256; password argon2id. Isi transkrip/audio/
  dokumen/pertanyaan tidak pernah masuk log.

## Mode Privat

Transkrip + Q&A lokal di browser (transformers.js/WebGPU atau
whisper.cpp WASM, embedding onnxruntime-web, LLM kecil WebLLM), data
di IndexedDB, tidak menyentuh server kecuali pengguna eksplisit
memilih jawaban AI cloud untuk satu pertanyaan. Lihat ADR 006.
Mode Privat tidak menghasilkan pengalaman operasi; mode Cloud yang
dioperasikan (deploy, monitoring, backup, incident).

## Observability

Log JSON terstruktur (structlog) dengan request_id; metrik Prometheus
(latency per tahap, RTF ASR, sesi live aktif, panjang antrean, biaya
LLM); `/healthz` + `/readyz`; `/metrics` hanya jaringan internal
(Caddy menolak meneruskannya); Sentry `send_default_pii=False`.
Alert awal + runbook: brief 14.4 dan `docs/runbook.md`.

## Keputusan (ADR)

| ADR | Keputusan |
| --- | --- |
| [001](adr/001-asr-engine.md) | Mesin ASR: faster-whisper baseline, sherpa-onnx dibandingkan lewat spike S1 |
| [002](adr/002-embedding-model.md) | multilingual-e5-small ONNX, 384 dimensi |
| [003](adr/003-llm-provider.md) | LLM lewat API di balik `LlmClient`, penyedia dipilih operator |
| [004](adr/004-fallback-lokal-untuk-tes.md) | Fallback lokal (fake/inline) agar tes & CI jalan tanpa kredensial |
| [005](adr/005-audio-tidak-dibackup.md) | Audio tidak dicadangkan (sementara menurut retensi) |
| [006](adr/006-mode-privat.md) | Mode Privat lokal di browser |
