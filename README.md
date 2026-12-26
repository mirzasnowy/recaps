# Recaps

> **Status 26 Desember 2026** — Recaps masih dalam persiapan closed beta. Pendaftaran publik dan pembayaran belum aktif. VM staging Oracle sudah tersedia. Pengujian layanan, pemulihan data, dan TLS masih berlangsung. [Pantau persiapan staging dan migrasi](https://github.com/mirzasnowy/recaps/issues/22).

Asisten rapat real-time dengan konteks pribadi. Rekam rapat (Google
Meet, Zoom web, Teams web, atau tatap muka lewat mikrofon), dapatkan
transkrip bahasa Indonesia/Inggris/campurannya, ringkasan dan action
items, lalu tanya apa saja — jawabannya berdasar transkrip rapat +
knowledge base pribadimu, lengkap dengan sitasi timestamp. Saat rapat
berjalan pun bisa bertanya: *"Rapat ini, sebaiknya saya jawab apa?"*

> Recaps adalah proyek yang masih dikembangkan untuk lingkaran kecil
> pengguna nyata (target 15–30 orang). Kami terbuka soal bagaimana data
> diproses — baca [Kebijakan Privasi](docs/privacy.md). Angka kinerja
> yang belum diukur ditulis jujur sebagai **BELUM DIUKUR** di
> [Engineering Notes](docs/engineering-notes.md).

## Fitur per fase

| Fase | Fitur |
| --- | --- |
| MVP | Auth email + Google, verifikasi email, reset password; upload rekaman (mp3/m4a/wav/mp4/webm) diproses di background; transkrip bertimestamp bisa diedit; ringkasan + action items otomatis; tanya rapat dengan sitasi, menjawab "Tidak ditemukan…" bila memang tidak ada |
| V1 | Rekam langsung dari tab + mikrofon; knowledge base pribadi (PDF/DOCX/TXT/catatan, RAG); jawaban sesuai konteks saya |
| V2 | Real-time: transkrip live + jawaban cepat saat rapat berjalan; Chrome extension (side panel, deteksi rapat, rekam dari tab, auto-detect selalu dengan persetujuan) |
| V3 | Mode Privat (transkrip + Q&A lokal di browser WebGPU, data di IndexedDB); pilihan mode per rapat; kuota & paket (billing sandbox, bukan menagih uang asli); PWA mobile |

Dua mode: **Cloud** (audio diproses di server, kualitas terbaik,
sinkron antar perangkat) dan **Privat** (tidak ada audio/transkrip
yang keluar dari perangkat, kualitas lebih rendah). Detail trade-off
di brief produk Bagian 5 dan [ADR 006](docs/adr/006-mode-privat.md).

## Arsitektur ringkas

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

Stack final (jangan diganti tanpa ADR): Python + FastAPI, SQLAlchemy
2.x + psycopg 3 + Alembic, Postgres 16 + pgvector, Redis + RQ, S3 API
(boto3; MinIO dev, R2/B2 prod), faster-whisper (baseline ASR) /
sherpa-onnx (streaming, dibandingkan lewat spike), Silero VAD,
multilingual-e5-small ONNX (embedding 384 dimensi), LLM lewat API di
balik antarmuka `LlmClient`, Next.js + TypeScript + Tailwind +
TanStack Query, Chrome Manifest V3 + Vite, Caddy, Docker Compose,
GitHub Actions. Penjelasan lengkap: [docs/architecture.md](docs/architecture.md).

## Menjalankan lokal (< 15 menit)

Prasyarat: Docker + Docker Compose, Python (pakai
[uv](https://docs.astral.sh/uv/)), Node.js LTS, ffmpeg, git.

```bash
git clone https://github.com/mirzasnowy/recaps.git
cd recaps
cp .env.example .env

# 1. Postgres+pgvector, Redis, MinIO (bucket recaps-audio + CORS otomatis)
docker compose -f docker-compose.dev.yml up -d
#    atau: ./scripts/dev-up.sh

# 2. API + migrasi
cd apps/api && uv sync && uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000     # terminal 1

# 3. Worker (terminal 2)
cd apps/api && uv run rq worker default --url redis://localhost:6379/0

# 4. Stream service real-time (terminal 3, opsional untuk fitur live)
cd apps/api && uv run uvicorn app.stream:app --reload --port 8001

# 5. Web (terminal 4)
cd apps/web && npm install && npm run dev            # http://localhost:3000
```

Selesai jika `GET http://localhost:8000/healthz` mengembalikan
`{"status":"ok"}`, `uv run pytest` lulus, dan web terbuka di
http://localhost:3000.

Catatan jujur soal kredensial eksternal:

- **LLM**: ringkasan + tanya jawab butuh `LLM_PROVIDER`/`LLM_API_KEY`/
  model di `.env`. Tanpa itu, pakai fallback lokal untuk tes
  (`ASR_ENGINE=fake`, `EMBED_MODEL_DIR` kosong, `QUEUE_MODE=inline`,
  `S3_ENDPOINT=local` — [ADR 004](docs/adr/004-fallback-lokal-untuk-tes.md)).
- **Model ASR/embedding**: faster-whisper mengunduh model saat pertama
  dipakai; embedding ONNX dihasilkan `./scripts/export-embedding.sh`.
- **Google login** butuh `GOOGLE_CLIENT_ID/SECRET`; **Stripe** hanya
  test mode; **SMTP** kosong di dev = tautan verifikasi dicetak ke konsol.
- **Extension**: `cd apps/extension && npm ci && npm run build`, lalu
  Load unpacked folder `dist/` (lihat `apps/extension/README.md`).

## Menjalankan produksi (Docker Compose)

Satu VPS (Ubuntu LTS, Docker), domain menunjuk ke VPS, hanya port
22/80/443 terbuka. Image ditarik dari GHCR oleh CD; manualnya:

```bash
# di VPS, mis. /opt/recaps
git clone https://github.com/mirzasnowy/recaps.git .   # atau salin file compose
cp .env.example .env && cp .env.web.example .env.web && cp .env.db.example .env.db
chmod 600 .env .env.web .env.db
# Edit .env: RECAPS_DOMAIN, DATABASE_URL/REDIS_URL memakai host
# postgres/redis (nama service), secret asli, kredensial LLM/storage.
TAG=latest docker compose pull
docker compose run --rm migrate        # alembic upgrade head
docker compose up -d
curl https://$RECAPS_DOMAIN/healthz
```

Panduan lengkap (hardening VPS, DNS, secrets GitHub, rollback,
backup/restore drill): [docs/deployment.md](docs/deployment.md).
Operasi harian: [docs/runbook.md](docs/runbook.md).

## Environment penting

| Variabel | Arti |
| --- | --- |
| `DATABASE_URL`, `REDIS_URL` | Postgres & Redis (di compose prod host = `postgres`/`redis`) |
| `S3_ENDPOINT/BUCKET/ACCESS_KEY/SECRET_KEY` | Object storage audio (MinIO dev, R2/B2 prod) |
| `LLM_PROVIDER/API_KEY/BASE_URL/MODEL_SUMMARY/MODEL_QA` | Penyedia LLM (kosong = nonaktif/fallback tes) |
| `ASR_ENGINE/ASR_MODEL`, `EMBED_MODEL_DIR` | Mesin ASR + model embedding ONNX |
| `QUEUE_MODE`, `S3_ENDPOINT=local`, `ASR_ENGINE=fake` | fallback lokal untuk tes/CI (ADR 004) |
| `PUBLIC_WEB_ORIGIN`, `EXTENSION_ORIGIN` | Origin yang diizinkan (CORS + WebSocket) |
| `RECAPS_DOMAIN`, `TAG` | Domain Caddy + tag image GHCR yang di-deploy |
| `MAX_LIVE_SESSIONS` | Batas sesi live serentak (dari hasil load test) |
| `GOOGLE_*`, `STRIPE_*`, `SMTP_*`, `SENTRY_DSN` | Integrasi eksternal (opsional/sandbox) |

Daftar lengkap berkomentar: [`.env.example`](.env.example).

## Struktur repo

```
recaps/
  README.md  CONTRIBUTING.md  SECURITY.md  LICENSE
  docker-compose.yml          # produksi
  docker-compose.dev.yml      # dev: postgres, redis, minio (+ init bucket)
  Caddyfile
  .env.example  .env.web.example  .env.db.example
  .github/workflows/          # ci, cd, codeql, release (+ dependabot, templates)
  apps/
    api/                      # FastAPI: REST (app.main) + stream WS (app.stream) + worker RQ
    web/                      # Next.js
    extension/                # Chrome MV3 (TypeScript + Vite)
  eval/                       # asr/ (WER), rag/ (hit@k, sitasi, penolakan), load/ (k6, klien WS)
  docs/                       # architecture, runbook, engineering-notes, deployment, privacy, terms, adr/
  scripts/                    # backup, restore, smoke, dev-up, export-embedding, make-icons
```

## Tes & evaluasi

```bash
cd apps/api && uv run ruff check . && uv run pytest -q   # unit + integrasi
cd apps/web && npm run typecheck && npm run build
cd apps/extension && npm run typecheck && npm run build
BASE=http://localhost:8000 ./scripts/smoke.sh            # smoke end-to-end
python3 eval/asr/wer.py eval/asr/clips.csv               # WER ASR (Spike S1)
python3 eval/rag/evaluate.py eval/rag/questions.jsonl eval/rag/results.jsonl
k6 run eval/load/k6.js                                   # load test HTTP
python3 eval/load/live_client.py --token <token> --wav rapat.wav --clients 5  # Spike S2
```

CI (`.github/workflows/ci.yml`) menjalankan semuanya yang relevan di
setiap PR; CD membangun image GHCR dan deploy ke VPS bila secrets
`DEPLOY_*` terisi. Alur branch/PR: [CONTRIBUTING.md](CONTRIBUTING.md).

## Status jujur

- Kode dibangun mengikuti brief produk + teknis; **angka kinerja
  (WER, latency, kapasitas sesi live, biaya) BELUM DIUKUR** sampai
  spike S1/S2, evaluasi RAG, dan load test dijalankan di perangkat/
  VPS target — tabel + cara mengukurnya ada di
  [docs/engineering-notes.md](docs/engineering-notes.md).
- Yang butuh kredensial/keputusan operator sebelum produksi nyata:
  penyedia + API key LLM (nama penyedia wajib ditulis di Kebijakan
  Privasi), Google OAuth, Stripe test keys, SMTP, domain + VPS,
  secrets deploy GitHub, akun Chrome Web Store (untuk rilis publik
  extension; awalnya Load unpacked).
- Billing hanya sandbox; tidak menagih uang asli.

## Lisensi

[MIT](LICENSE).
