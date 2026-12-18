# ADR 004: Fallback lokal untuk tes

- Status: diterima
- Tanggal: 2026-12-19

## Konteks

Tes, CI, dan pengembangan awal harus jalan tanpa kredensial eksternal
(LLM, Google, Stripe, SMTP), tanpa mengunduh model ASR/embedding, dan
tanpa object storage — tetapi jalur kode yang diuji harus jalur yang
sama dengan produksi.

## Keputusan

Mode fallback eksplisit lewat env, hanya untuk tes/dev/CI:
`ASR_ENGINE=fake` (FakeAsrEngine), `EMBED_MODEL_DIR` kosong (vektor hashing
deterministik 384 dimensi), `QUEUE_MODE=inline` (job sinkron),
`S3_ENDPOINT=local` (file lokal pengganti S3), LLM kosong/fake
(FakeLlmClient, boleh dengan jeda tetap untuk load test), SMTP kosong
= tautan dicetak ke konsol. CI menyalakan mode ini; produksi wajib
mematikannya (`APP_ENV=prod`).

## Alasan

Tes integrasi cepat, murah, deterministik; kontributor baru bisa
menjalankan proyek < 15 menit tanpa akun pihak ketiga.

## Konsekuensi

Fallback tidak boleh menyamar sebagai hasil asli: transkrip/ringkasan
fake hanya muncul di lingkungan tes. Smoke produksi memakai jalur
asli. Setiap antarmuka (ASR, embedding, LLM, storage, queue) wajib
punya implementasi fake yang setia kontrak.

## Alternatif yang ditolak

- Mock di setiap tes secara ad-hoc: kontrak mudah menyimpang.
- Mewajibkan kredensial asli di CI: rahasia bocor + biaya + flaky.
