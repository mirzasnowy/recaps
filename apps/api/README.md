# Recaps API

Backend Recaps: API REST (FastAPI), stream service WebSocket live, dan worker
RQ. Stack sesuai brief teknis: Python + FastAPI + Pydantic v2, SQLAlchemy 2
sinkron + psycopg3, Alembic, Postgres 16 + pgvector, Redis + RQ, S3/boto3
(MinIO dev / R2 prod), faster-whisper (baseline) + adapter sherpa-onnx,
Silero/energy VAD, multilingual-e5-small ONNX 384d, LLM lewat abstraksi
`LlmClient`, structlog, prometheus-client, Sentry opsional, argon2id.

## Menjalankan (produksi / Docker Compose)

Layanan dari image yang sama (`Dockerfile` di folder ini):

```bash
# api
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
# stream (WebSocket live)
uvicorn app.stream:app --host 0.0.0.0 --port 8001
# worker
rq worker default --url redis://redis:6379/0
# migrasi
alembic upgrade head
# watchdog + cleanup retensi (jadwalkan tiap 10 menit / harian)
python -m app.jobs.cleanup
```

Prasyarat produksi: Postgres 16 dengan ekstensi pgvector, Redis, bucket S3
(MinIO/R2/B2) privat dengan CORS `PUT` dari `PUBLIC_WEB_ORIGIN`, ffmpeg di
image (sudah termasuk), model embedding ONNX di `EMBED_MODEL_DIR` (export
sekali: `optimum-cli export onnx --model intfloat/multilingual-e5-small
models/multilingual-e5-small-onnx/`), dan `LLM_API_KEY` untuk LLM sungguhan.

## Menjalankan (dev lokal tanpa Docker)

Tanpa Postgres/Redis/MinIO/model pun sistem tetap bekerja penuh lewat
fallback di bawah:

```bash
cd apps/api
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'        # atau: uv sync --extra dev
export APP_ENV=dev DATABASE_URL=sqlite:///./recaps-dev.db \
       REDIS_URL= S3_ENDPOINT= QUEUE_MODE=inline ASR_ENGINE=fake
alembic upgrade head
uvicorn app.main:app --reload --port 8000
uvicorn app.stream:app --reload --port 8001   # terminal lain
```

`ASR_ENGINE=fake` hanya untuk dev/tes (transkrip deterministik). Untuk ASR
sungguhan pasang extra ML dan pakai engine aslinya:

```bash
pip install -e '.[ml]'         # faster-whisper, sherpa-onnx, onnxruntime, transformers
export ASR_ENGINE=faster_whisper ASR_MODEL=small
export EMBED_MODEL_DIR=./models/multilingual-e5-small-onnx
```

## Tes dan lint

```bash
ruff check .
pytest -q
```

Tes memakai SQLite + storage lokal + FakeASR + LLM ekstraktif, jadi tidak
butuh layanan eksternal. Cakupan: isolasi antar pengguna (semua endpoint
ber-id = 404), auth + rate limit, pipeline upload sampai ringkasan,
idempotensi job, ask SSE + sitasi + penolakan, KB, kuota + konkurensi
reserve, hapus akun, webhook billing idempotent, chunking/parser, log tanpa
isi pengguna, dan live WebSocket dengan klien uji.

## Konfigurasi (environment)

Mengikuti `.env.example` brief: `APP_ENV`, `DATABASE_URL`, `REDIS_URL`,
`S3_ENDPOINT`, `S3_REGION`, `S3_BUCKET` (default `recaps-audio`),
`S3_ACCESS_KEY`, `S3_SECRET_KEY`, `SESSION_COOKIE_NAME` (default
`recaps_session`), `SESSION_TTL_DAYS`, `LLM_PROVIDER`, `LLM_API_KEY`,
`LLM_MODEL_SUMMARY`, `LLM_MODEL_QA`, `ASR_ENGINE`, `ASR_MODEL`,
`EMBED_MODEL_DIR`, `SENTRY_DSN`, `PUBLIC_WEB_ORIGIN`.

Tambahan (didokumentasikan di `app/config.py`): `LLM_BASE_URL` (default
`https://api.openai.com/v1`), `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`,
`GOOGLE_REDIRECT_URI`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`,
`STRIPE_PRICE_PLUS`, `EXTENSION_ORIGIN`, `PUBLIC_WS_URL`, `QUEUE_MODE`
(`auto|rq|inline`), `LOCAL_STORAGE_DIR`, `STORAGE_SIGNING_SECRET` (wajib
diganti di produksi bila storage lokal dipakai), `MAX_UPLOAD_BYTES`,
`MAX_DOCUMENT_BYTES`, `MAX_LIVE_SESSIONS`, `SMTP_HOST/PORT/USER/PASSWORD/FROM`,
`METRICS_TOKEN`, `EXPOSE_DEV_TOKENS` (hanya dev/tes), `RETRIEVAL_MIN_SCORE`,
`ASK_RATE_PER_MINUTE`, `WS_HEARTBEAT_TIMEOUT_SEC`, `SHERPA_MODEL_DIR`,
`SILERO_VAD_MODEL`, `PRICES_PATH`, `RELEASE`, `EMBED_MODEL_NAME`.

Harga estimasi biaya ada di `prices.yaml` (LLM per 1 juta token, ASR per
menit), tidak ditulis keras di kode.

## API ringkas

Semua di bawah `/api/v1`, error seragam
`{"error": {"code", "message", "request_id"}}`, data orang lain selalu 404,
daftar memakai paginasi kursor (`?limit=&cursor=`).

- Auth: `POST /auth/register|login|logout|verify-email|forgot-password|reset-password`,
  `GET /auth/google` + `GET /auth/google/callback` (OAuth, env-configured)
- Akun: `GET|PATCH|DELETE /me`, `GET /me/export`, `DELETE /me/data`,
  `POST|GET /api-tokens`, `GET|DELETE /api-tokens/{id}`
- Rapat: `POST|GET /meetings`, `GET|PATCH|DELETE /meetings/{id}`,
  `POST /meetings/{id}/upload-url`, `POST /meetings/{id}/complete-upload`,
  `GET /meetings/{id}/transcript`, `PATCH /meetings/{id}/segments/{idx}`,
  `GET /meetings/{id}/summary`, `GET /meetings/{id}/events` (SSE),
  `POST /meetings/{id}/ask` (SSE: `token`/`citations`/`done`/`error`)
- KB: `POST /documents/upload-url`, `POST /documents/{id}/complete-upload`,
  `POST /documents/note`, `GET /documents`, `GET|DELETE /documents/{id}`,
  `POST /ask` (KB saja, SSE), `POST /qa/{id}/feedback`
- Lainnya: `GET /usage`, `POST /live/ws-ticket`, `POST|GET /consents`,
  `POST /billing/checkout`, `POST /billing/webhook` (Stripe sandbox;
  503 `billing_not_configured` bila belum dikonfigurasi)
- Operasional: `GET /healthz`, `GET /readyz`, `GET /metrics` (jaringan
  internal saja; jangan diteruskan reverse proxy ke publik)
- Live: WebSocket `GET /ws/live?ticket=...` di stream service (port 8001),
  protokol pesan teks JSON + frame biner PCM 16 kHz mono s16le

Cookie sesi `recaps_session` HttpOnly, SameSite=Lax, Secure kecuali dev.
Token sesi/API/email hanya disimpan sebagai hash SHA-256. Password argon2id.

## ADR singkat: keputusan fallback

Konteks: brief mewajibkan stack produksi Postgres+pgvector/Redis/MinIO dan
model ML, tetapi pengembangan dan tes harus bisa jalan di mesin tanpa
Docker, tanpa API key LLM, dan tanpa file model. Keputusan: setiap lapisan
punya fallback jujur yang aktif hanya bila komponen aslinya tidak
dikonfigurasi/tidak tersedia, dan statusnya terlihat di `/readyz`:

| Lapisan | Produksi | Fallback (dev/tes) |
| --- | --- | --- |
| Database | Postgres 16 + pgvector, cosine `<=>`, tsvector, advisory lock | SQLite: embedding JSON, cosine Python, lock proses; migrasi yang sama |
| Queue | Redis + RQ (retry 2x) | `QUEUE_MODE=inline` sinkron, atau thread lokal bila Redis absen |
| Rate limit / tiket WS / sesi live | Redis | In-memory satu proses |
| Storage | S3 presigned PUT (MinIO/R2) | Disk lokal + endpoint `PUT/GET /api/v1/storage/{key}` bertanda tangan HMAC, hanya bila `S3_ENDPOINT` kosong/`local` |
| LLM | OpenAI-compatible (`LLM_BASE_URL`/`LLM_API_KEY`) | `ExtractiveLlmClient` (ringkasan/Q&A ekstraktif bersitasi), model tercatat `extractive-fallback` |
| Embedding | multilingual-e5-small ONNX 384d (`query:`/`passage:`) | `HashingEmbedder` 384d deterministik, nama tercatat di `/readyz` |
| ASR | faster-whisper / sherpa-onnx | `FakeAsrEngine` deterministik (`ASR_ENGINE=fake`, khusus tes) |
| VAD | Silero ONNX | Energy VAD (RMS) untuk pseudo-streaming Strategi B |
| Email | SMTP transaksional | Tanpa SMTP email dilewati; token dev hanya bila `EXPOSE_DEV_TOKENS=true` di dev/tes |
| Billing | Stripe test mode | 503 `billing_not_configured` yang jujur, plan tidak berubah |

Konsekuensi: fallback bukan pengganti stack produksi. Compose produksi
tetap Postgres/Redis/MinIO, dan kualitas ASR/embedding/LLM fallback tidak
boleh diklaim setara model asli. Mengganti model embedding berarti membuat
ulang semua vektor (dimensi terkunci 384).

## Catatan keamanan dan operasi

- Isi transkrip, pertanyaan, jawaban, dokumen, token, dan password tidak
  pernah masuk log/Sentry (ada tesnya). Log structlog JSON dengan
  `request_id`; metrik Prometheus sesuai Bagian 14.2 brief.
- Upload: whitelist content-type, batas ukuran, kunci objek dibuat server
  (`u/{user_id}/m/{meeting_id}/original`), verifikasi HEAD saat complete,
  ffmpeg list-args dengan timeout, nama file pengguna tidak pernah masuk
  perintah.
- Kuota reserve-then-settle dengan `pg_advisory_xact_lock` per pengguna;
  job gagal permanen mendapat kompensasi negatif.
- Retensi: audio dihapus setelah transkrip jadi bila
  `audio_retention_days=0` (default); cleanup berkala menangani retensi
  audio/transkrip dan token kedaluwarsa; watchdog menandai rapat
  `processing` yang menggantung.
