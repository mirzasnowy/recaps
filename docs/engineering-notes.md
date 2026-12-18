# Engineering Notes — angka ukur Recaps

Semua angka kinerja proyek ini dicatat di sini dengan tanggal, commit,
dan spesifikasi perangkat. Angka yang sudah terukur ada di bagian pertama; tabel evaluasi
berikutnya berstatus BELUM DIUKUR beserta cara mengukurnya. Jangan
mengutip target/hipotesis brief sebagai hasil.

Aturan: ukur = angka tertulis dari alat di `eval/` atau metrik
produksi. Setiap perubahan chunking/prompt/model mengulang evaluasi
terkait dan menambah baris baru (sebelum vs sesudah), bukan menimpa.

## Terukur saat implementasi awal (19 Des 2026, VM dev lokal)

Jalur yang diukur: fallback lokal (SQLite, storage disk lokal, FakeASR,
LLM ekstraktif, hashing embedder) — **bukan** angka produksi/model asli.

| Ukuran | Hasil |
| --- | --- |
| Tes backend (`pytest`) | 45 lulus, 0 gagal (11,4 dtk) |
| Lint backend (`ruff check`) | bersih |
| Migrasi Alembic SQLite upgrade→downgrade→upgrade | OK (14 tabel) |
| Build web Next.js | hijau, 17 rute; First Load JS bersama 103 kB |
| Typecheck + lint web, typecheck + build extension | hijau |
| Smoke E2E `scripts/smoke.sh` (register→upload wav 64.044 B→proses→done→ask SSE) | OK, total 0,77 dtk |
| `timings_ms` ask pada smoke itu (n=1, ekstraktif) | embed 0, retrieve 6, llm_first_token 6, total 7 ms |

Belum terukur di VM ini (tidak ada Docker): Postgres+pgvector asli,
Redis/RQ asli, MinIO/R2 presigned, faster-whisper/sherpa/Silero/ONNX
e5 model asli, Google OAuth dan Stripe ke layanan asli, build image
Docker. CI GitHub menjalankan migrasi ke Postgres+pgvector dan build
image; hasilnya terlihat di tab Actions repo.

## S1 — Perbandingan ASR (brief 9.3)

Cara mengukur: 10 klip 1–3 menit (4 id, 3 en, 3 campuran) + transkrip
acuan manual, jalankan tiap kandidat, hitung WER dengan normalizer
yang sama (`eval/asr/wer.py`), catat RTF + puncak memori di server
target. Keputusan: WER campuran terbaik selama RTF batch < 0.5 → ADR 001.

| Tanggal | Commit | Mesin/model | WER id | WER en | WER campuran | RTF | Puncak memori | Perangkat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BELUM DIUKUR | | faster-whisper small int8 | | | | | | |
| BELUM DIUKUR | | faster-whisper medium int8 | | | | | | |
| BELUM DIUKUR | | sherpa-onnx (model: ___) | | | | | | |

## Tes penerimaan embedding (brief 9.4)

Cara mengukur: (1) cosine ONNX vs sentence-transformers untuk 20
kalimat, tiap pasangan ≥ 0.99; (2) parafrase lebih mirip daripada tak
terkait; (3) waktu per batch di CPU server target.

| Tanggal | Commit | Cosine min (20 kalimat) | Parafrase > tak terkait? | ms/batch (16 teks) | Perangkat |
| --- | --- | --- | --- | --- | --- |
| BELUM DIUKUR | | | | | |

## S2 — Kelayakan real-time (brief 10.4)

Cara mengukur: `eval/load/live_client.py` mengirim wav kecepatan
nyata ke `/ws/live`, 1/3/5/8 klien bersamaan di VPS target; ukur jeda
akhir ucapan → final (p50/p95), RTF, CPU, memori. `MAX_LIVE_SESSIONS`
disetel sedikit di bawah N tertinggi yang p95 jedanya < ~4 detik.

| Tanggal | Commit | Klien | Jeda final p50 | Jeda final p95 | CPU | Memori | Server |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BELUM DIUKUR | | 1 | | | | | |
| BELUM DIUKUR | | 3 | | | | | |
| BELUM DIUKUR | | 5 | | | | | |
| BELUM DIUKUR | | 8 | | | | | |

Keputusan `MAX_LIVE_SESSIONS`: BELUM DITENTUKAN (nilai env saat ini
adalah placeholder awal, bukan hasil ukur).

## Latency tanya jawab live (brief 10.5)

Target hipotesis brief: embed < 50 ms, retrieval KB < 50 ms, prompt
< 10 ms, LLM token pertama < 1500 ms, total < 3000 ms. Cara mengukur:
`timings_ms` di `qa_logs` + histogram `qa_stage_seconds`, laporkan
p50/p95 dari data nyata (bukan satu percobaan).

| Tanggal | Commit | n | embed p50/p95 | retrieve p50/p95 | llm_first_token p50/p95 | total p50/p95 |
| --- | --- | --- | --- | --- | --- | --- |
| BELUM DIUKUR | | | | | | |

## Evaluasi RAG (brief 16.3)

Cara mengukur: set 50–100 pertanyaan (70% bisa dijawab, 30% tidak,
20% uji tertutup), jalankan sistem, nilai manual 0/0.5/1, hitung
dengan `eval/rag/evaluate.py`.

| Tanggal | Commit | n | hit@3 | hit@6 | Validitas sitasi | Akurasi penolakan | Penolakan keliru | Skor manual |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BELUM DIUKUR | | | | | | | | |

## Load test HTTP (brief 16.4)

Cara mengukur: `eval/load/k6.js` (FakeLlmClient), beban 1/5/10/20 VU,
catat p95 + error rate, perbaiki satu bottleneck, ulangi.

| Tanggal | Commit | VU | p95 | Error rate | Bottleneck | Perbaikan |
| --- | --- | --- | --- | --- | --- | --- |
| BELUM DIUKUR | | | | | | |

## Biaya (brief produk 9 & 13)

Cara mengukur: `usage_events` (asr_seconds, llm_in/out_tokens,
embed_tokens, storage_bytes) + tabel harga `prices.yaml`; biaya per
menit rapat dan per pertanyaan, sebelum/sesudah optimasi (cache,
pemotongan konteks, model lebih kecil). Estimasi brief USD 15–50/bln
adalah hipotesis, bukan hasil.

| Periode | Pengguna aktif | Menit rapat | Biaya LLM | Biaya infra | Biaya/menit | Biaya/pertanyaan |
| --- | --- | --- | --- | --- | --- | --- |
| BELUM DIUKUR | | | | | | |

## Latihan kegagalan & insiden (brief 16.5)

Matikan Postgres/Redis, bunuh worker di tengah job, isi disk, LLM
timeout (fake), kedaluwarsakan sesi — catat perilaku + perbaikan.
Post-mortem insiden nyata ditautkan di sini dan halaman Status.

| Tanggal | Jenis (latihan/insiden) | Ringkasan | Dampak | Tindakan perbaikan |
| --- | --- | --- | --- | --- |
| BELUM DILAKUKAN | | | | |
