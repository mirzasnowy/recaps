# ADR 002: Model embedding

- Status: diterima
- Tanggal: 2026-12-19

## Konteks

Pencarian semantik atas chunk transkrip + knowledge base pribadi
multibahasa, jalan di CPU VPS kecil, disimpan di pgvector.

## Keputusan

`intfloat/multilingual-e5-small` diexport ke ONNX
(`scripts/export-embedding.sh`), dijalankan ONNX Runtime CPU, vektor
384 dimensi, awalan `query:`/`passage:` wajib, hasil dinormalisasi.
Kolom `vector(384)` + indeks HNSW cosine; pencarian per rapat cukup
filter `meeting_id` + urut jarak.

## Alasan

Multilingual (termasuk Indonesia), kecil, satu sistem DB untuk data
biasa + vektor, dan jalur ONNX adalah tujuan portofolio proyek.

## Konsekuensi

Dimensi terkunci ke model ini: ganti model = buat ulang semua vektor
+ ubah dimensi kolom + ADR baru. Tes penerimaan (cosine ONNX vs
sentence-transformers >= 0.99, parafrase, waktu batch) wajib sebelum
percaya hasil export. Nama model dicatat di config.

## Alternatif yang ditolak

- Embedding API berbayar: biaya per token + teks pengguna keluar.
- Model lebih besar: CPU/memori VPS dan latency belum tentu sepadan;
  buktikan lewat evaluasi RAG dulu.
- Vector DB terpisah: sistem tambahan untuk skala puluhan pengguna.
