# ADR 006: Mode Privat

- Status: diterima sebagai arah V3; ruang lingkup final menunggu Spike S3
- Tanggal: 2026-12-19

## Konteks

Sebagian pengguna ingin data rapat sensitif tetap di perangkat.
Mode Cloud tidak boleh diklaim privacy-first; pembeda produk adalah
opsi yang benar-benar lokal, dengan trade-off kualitas yang jujur.

## Keputusan

Mode Privat berjalan lokal di browser: ASR transformers.js/WebGPU
atau whisper.cpp WASM, embedding onnxruntime-web, LLM kecil WebLLM,
penyimpanan IndexedDB. Tidak ada audio/transkrip yang dikirim ke
server, kecuali pengguna eksplisit memilih "Jawab dengan AI cloud"
untuk satu pertanyaan (hanya potongan teks relevan yang dikirim,
dengan konfirmasi jelas). Pilihan mode per rapat sebelum merekam.

## Alasan

Kejujuran data adalah prinsip produk; mode lokal adalah cerita
trade-off yang kuat dan fitur pembeda dari pesaing.

## Konsekuensi

Kualitas ASR/jawaban lebih rendah dan dinyatakan di UI; butuh laptop
GPU/CPU kuat + Chrome; tidak sinkron antar perangkat (opsional export
terenkripsi). Mode Privat dibangun fase akhir dan tidak menggantikan
pengalaman operasi mode Cloud. Spike S3 mengukur kecepatan + ukuran
model; bila waktu kurang, ruang lingkup dipotong menjadi transkrip +
penyimpanan lokal saja.

## Alternatif yang ditolak

- Klaim "privat" untuk mode Cloud: tidak jujur.
- Aplikasi desktop lebih dulu: hanya bila ada kebutuhan nyata (audio sistem).
