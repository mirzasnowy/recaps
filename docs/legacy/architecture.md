# Arsitektur dan arus data

```mermaid
flowchart TD
    P[PWA] --> C[Caddy]
    E[Extension] --> C
    P --> I[IndexedDB dan Whisper ONNX]
    C --> W[web 3000]
    C --> A[api 8000]
    C --> S[stream 8001]
    A --> D[PostgreSQL pgvector 5432]
    S --> D
    A --> R[Redis 6379]
    S --> R
    R --> Q[RQ worker]
    Q --> D
    P -->|PUT bertanda tangan| O[Object storage privat]
    A --> O
    Q --> O
    S --> M[ASR CPU]
    Q --> M
    A --> L[LLM atau ekstraktif]
    Q --> L
```

[Compose](../../docker-compose.yml), [Caddy](../../Caddyfile) dan [opsi runtime](../../apps/api/app/config.py) adalah sumber nama dan port. Caddy meneruskan `/api/*`, `/readyz`, `/healthz` ke API, `/ws/*` ke stream dan sisanya ke web; endpoint metrik internal. Worker tidak melayani HTTP. Service `migrate` menjalankan Alembic sekali. Postgres menyimpan relasi pemilik, Redis untuk antrean, limit, kehadiran dan tiket. S3 menyimpan audio/dokumen cloud privat. Implementasi CD saat snapshot memakai `127.0.0.1:19081` via [overlay kecil](../../docker-compose.small.yml), khusus rencana Tencent. Origin Oracle target memakai Caddy 80/443.

| Alur | Implementasi dan kegagalan penting |
|---|---|
| Upload audio | Buat rapat, minta URL, PUT langsung, konfirmasi ukuran, enqueue, normalisasi, ASR, indeks, ringkas, SSE status. Ada risiko upload ditinggal dan decode mahal. [Router](../../apps/api/app/routers/meetings.py) · [Job](../../apps/api/app/jobs/process_meeting.py). |
| Rekam live | Dengan persetujuan rekam, ambil tiket singkat dan sekali pakai, kirim PCM melalui WebSocket, urutkan segmen VAD/ASR dan selesaikan lewat worker. Jika putus, periksa finalisasi dan lease Redis. [Stream](../../apps/api/app/stream.py) · [Tiket](../../apps/api/app/services/state.py). |
| Referensi dan Q&A | Dokumen diurai dan diindeks per pemilik. Retrieval transkrip/dokumen memberi konteks terbatas, Q&A SSE dan kutipan. ID kutipan valid belum menjamin dukungan faktual. [Index](../../apps/api/app/jobs/index_document.py) · [QA](../../apps/api/app/services/qa.py). |
| Mode Privat | Tanpa akun, IndexedDB menyimpan audio/catatan. Whisper worker setelah unduh memproses file atau rekaman selesai. Web Speech adalah pilihan berbeda yang bisa memakai layanan browser. Salinan cloud dan AI eksternal memerlukan tindakan sadar; penegakan upload backend perlu audit. [Penyimpanan](../../apps/web/src/lib/private.ts) · [Whisper](../../apps/web/src/lib/browser-whisper.ts) · [Catatan cloud](../../apps/api/app/routers/notes.py). |
| BYOK | Profil transkripsi dan teks terpisah. Kunci di memori tab, permintaan dari browser ke provider yang kompatibel, termasuk endpoint kustom dengan persetujuan dan CORS. Biaya di akun provider pengguna. [Client](../../apps/web/src/lib/device-ai.ts). |
| Billing | Checkout dan webhook menyinkronkan entitlement. Jangan aktifkan sampai guard event dan smoke Stripe lulus. [Billing](../../apps/api/app/routers/billing.py). |
| Extension | Token bearer disimpan pengguna, lookup digest di backend, untuk WS dan kerja yang terkait rapat. Scope minimum dan TTL wajib diperketat. [Extension](../../apps/extension/src/api.ts) · [Auth](../../apps/api/app/deps.py). |

**Target** Oracle ARM 2 OCPU/12 GB menjadi origin utama dan menampung ASR/DB/worker. Tencent menjalankan relay, uptime dari luar, status/maintenance terpisah, backup terenkripsi kedua dan job ringan. Jika Oracle mati, Tencent hanya memberitahu/status dan menyediakan salinan pemulihan. Saat Redis tidak sehat, API/stream produksi tidak boleh berpindah ke state per proses. Storage gagal berarti hentikan upload dan retry sesuai status objek. LLM gagal berarti tampilkan kesalahan atau hasil ekstraktif yang diberi label. Peta risiko ada di [blockers](blockers.md).
