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

[Compose](../../docker-compose.yml), [Caddy](../../Caddyfile) dan [opsi runtime](../../apps/api/app/config.py) adalah sumber nama dan port. Caddy meneruskan `/api/*`, `/readyz`, `/healthz` ke API, `/ws/*` ke stream dan sisanya ke web; endpoint metrik internal. Worker tidak melayani HTTP. Service `migrate` menjalankan Alembic sekali. Postgres menyimpan relasi pemilik, Redis untuk antrean, limit, kehadiran dan tiket. S3 menyimpan audio/dokumen cloud privat. [Overlay kecil](../../docker-compose.small.yml) yang memakai `127.0.0.1:19081` hanya untuk QA historis. CD tidak lagi terhubung ke Tencent. Origin Oracle target memakai Caddy 80/443.

| Alur | Implementasi dan kegagalan penting |
|---|---|
| Upload audio | Buat rapat, minta URL, PUT langsung, konfirmasi ukuran, enqueue, normalisasi, ASR, indeks dan ringkasan. [Halaman unggah](../../apps/web/src/app/app/new/page.tsx) membaca status melalui GET berkala. Lihat [jejak unggahan](#jejak-unggahan-cloud). |
| Rekam live | Dengan persetujuan rekam, ambil tiket singkat dan sekali pakai, kirim PCM melalui WebSocket, urutkan segmen VAD/ASR dan selesaikan lewat worker. Jika putus, periksa finalisasi dan lease Redis. [Stream](../../apps/api/app/stream.py) · [Tiket](../../apps/api/app/services/state.py). |
| Referensi dan Q&A | Dokumen diurai dan diindeks per pemilik. Retrieval transkrip/dokumen memberi konteks terbatas, Q&A SSE dan kutipan. ID kutipan valid belum menjamin dukungan faktual. [Index](../../apps/api/app/jobs/index_document.py) · [QA](../../apps/api/app/services/qa.py). |
| Mode Privat | Tanpa akun, IndexedDB menyimpan audio/catatan. Whisper worker setelah unduh memproses file atau rekaman selesai. Web Speech adalah pilihan berbeda yang bisa memakai layanan browser. Salinan cloud dan AI eksternal memerlukan tindakan sadar; backend menolak upload dan tiket live untuk rapat private. [Penyimpanan](../../apps/web/src/lib/private.ts) · [Whisper](../../apps/web/src/lib/browser-whisper.ts) · [Catatan cloud](../../apps/api/app/routers/notes.py). |
| BYOK | Profil transkripsi dan teks terpisah. Kunci di memori tab, permintaan dari browser ke provider yang kompatibel, termasuk endpoint kustom dengan persetujuan dan CORS. Biaya di akun provider pengguna. [Client](../../apps/web/src/lib/device-ai.ts). |
| Billing | Checkout dan webhook menyinkronkan entitlement. Jangan aktifkan sampai guard event dan smoke Stripe lulus. [Billing](../../apps/api/app/routers/billing.py). |
| Extension | Token bearer disimpan pengguna, lookup digest di backend, untuk WS dan kerja yang terkait rapat. Masa berlaku 30 hari, maksimal tiga token aktif, sesi baru untuk membuat token dan empat rute POST untuk rapat yang dibuat dengan token itu. [Extension](../../apps/extension/src/api.ts) · [Auth](../../apps/api/app/deps.py). |

## Jejak unggahan Cloud

Di [preview lokal](runbook.md#preview-lokal), amati Network saat mengunggah WAV sintetis. Rute API berikut memakai awalan `/api/v1`.

| Tahap | Apa yang terjadi | Pemeriksaan pertama jika gagal |
|---|---|---|
| Pilih file | [UploadForm](../../apps/web/src/app/app/new/page.tsx) memeriksa format, ukuran dan file kosong di `pickFile`. Tombol **Unggah dan proses** memanggil `submit`. | Jika belum ada POST, periksa pesan validasi dan kuota di halaman. |
| Buat dan reservasi | [Router rapat](../../apps/api/app/routers/meetings.py) menerima `POST /meetings` (201) lalu `POST /meetings/{id}/upload-url` (200). [uploads.py](../../apps/api/app/services/uploads.py) mencadangkan kapasitas sebelum menerbitkan URL. Status berubah dari `created` ke `uploading`. | Baca HTTP status, `error.code` dan `X-Request-ID`. Cari `http_request` dengan ID itu di terminal API. |
| Kirim isi file | [putFileWithProgress](../../apps/web/src/lib/api.ts) melakukan PUT ke URL bertanda tangan. [Preview](../../apps/api/app/routers/storage_local.py) menyimpan objek di `data/preview/storage/` relatif terhadap `apps/api`. Pada S3, PUT langsung ke [bucket privat](../../apps/api/app/services/storage.py). | Periksa status PUT, masa berlaku URL serta header yang diminta. Di S3 periksa CORS bucket. Hindari menyalin URL lengkap ke log. |
| Konfirmasi | `POST /meetings/{id}/complete-upload` (202) mengecek pemilik, reservasi dan ukuran objek. API menyimpan status `queued` lalu memanggil [enqueue](../../apps/api/app/services/queue.py). | Bila terus `queued`, periksa pengiriman job dari API, antrean Redis `default` dan worker. Di preview job berjalan langsung dalam proses API sehingga respons bisa sudah memuat `done`. |
| Proses | [process_meeting](../../apps/api/app/jobs/process_meeting.py) memeriksa audio, menormalisasi WAV, menghitung kuota, menjalankan ASR dan menyimpan segmen, potongan indeks serta ringkasan di [database](../../apps/api/app/models.py). Dengan retensi audio nol, worker menghapus audio setelah sukses. | Periksa `error_code` rapat. Cari `process_meeting_asr_failed`, `process_meeting_llm_failed` atau `process_meeting_failed` di terminal API preview atau log worker Compose. |
| Tampilkan hasil | Setelah konfirmasi, `UploadForm` langsung memanggil `GET /meetings/{id}` lalu mengulang tiap 3 detik hingga `done` atau `failed`. Endpoint SSE `/meetings/{id}/events` tersedia terpisah. | Jika hasil tidak muncul, cek respons GET terbaru. UI mencoba lagi saat GET gagal. Di Compose gunakan `docker compose logs --since 10m --tail 100 api worker`. |

## Target infrastruktur

Oracle ARM 2 OCPU/12 GB menjadi origin utama dan menampung ASR/DB/worker. Tencent direncanakan menjalankan [pemantauan eksternal](observability.md), alert dan status/maintenance terpisah, backup terenkripsi kedua dan job ringan. Relay Caddy/NATS lama berada di luar alur Recaps. Jika Oracle mati, Tencent hanya memberitahu/status dan menyediakan salinan pemulihan. Saat Redis tidak sehat, API/stream produksi tidak boleh berpindah ke state per proses. Storage gagal berarti hentikan upload dan retry sesuai status objek. LLM gagal berarti tampilkan kesalahan atau hasil ekstraktif yang diberi label. Peta risiko ada di [blockers](blockers.md).
