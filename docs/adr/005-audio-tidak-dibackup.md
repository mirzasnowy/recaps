# ADR 005: Audio tidak dicadangkan

- Status: diterima
- Tanggal: 2026-12-19

## Konteks

Audio rapat adalah data paling sensitif dan paling besar. Kebijakan
retensi default menghapus audio segera setelah transkrip jadi
(pengguna bisa memilih menyimpan lebih lama). Backup harian mencakup
Postgres (transkrip, ringkasan, chunk, usage).

## Keputusan

Audio di object storage sengaja TIDAK masuk backup. Backup =
`pg_dump -Fc` harian, terenkripsi sebelum unggah ke penyedia/bucket
berbeda, retensi 14 harian + 8 mingguan, restore diuji bulanan.

## Alasan

Mengurangi permukaan risiko data sensitif dan biaya storage;
transkrip adalah artefak yang dipertahankan produk.

## Konsekuensi

Kehilangan object storage = audio hilang permanen (transkrip tetap).
Pengguna yang memilih retensi audio panjang harus paham audio tidak
ikut dicadangkan; nyatakan di Kebijakan Privasi. Penghapusan data
pengguna mencakup storage + DB, dan salinan backup lama kedaluwarsa
sesuai retensi (sampaikan jangka waktunya).

## Alternatif yang ditolak

- Backup audio penuh: biaya + risiko tidak sebanding untuk data sementara.
- Tanpa backup DB: tidak bisa diterima; restore drill wajib.
