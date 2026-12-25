# Legacy Recaps

**Tahan rilis.** Mulai dari [checklist](checklist.md). Oracle Singapore sudah memiliki jaringan dan bucket privat. A1 gagal dialokasikan karena kapasitas. Tencent Jakarta mengirim alarm uji otomatis melalui OCI Notifications dan menyimpan salinan drill terenkripsi. Evaluasi awal lokal menemukan kegagalan kualitas. Belum ada origin ARM, DNS staging, TLS, atau undangan. Relay Caddy/NATS tetap terpisah.

## Mulai di laptop

1. Baca [handover](handover.md) dan jalankan [preview lokal](runbook.md#preview-lokal). Coba Mode Privat dengan WAV sintetis tanpa akun. Tunjukkan di mana audio dan transkrip tersimpan, lalu jelaskan pilihan yang mengirim data keluar perangkat.
2. Setelah mencoba aplikasi, buka [diagram dan jejak unggahan Cloud](architecture.md#jejak-unggahan-cloud). Pakai akun uji lokal dan WAV yang sama. Ikuti satu unggahan dari tombol pilih file sampai status akhir.
3. Baca [blocker](blockers.md) yang sesuai dengan tiketmu. Untuk latihan B01, bandingkan dokumen pendek dan dokumen yang melampaui batas teks di [tes Referensi](runbook.md#latihan-referensi). Tunjukkan perubahan kecil beserta tes regresinya.

**Demo balik 10 menit.** Selama 3 menit jalankan satu alur. Gunakan 4 menit untuk menunjukkan permintaan, kode dan penyimpanan. Gunakan 3 menit terakhir untuk memperlihatkan kegagalan, pemeriksaan pertama, serta hasil sebelum dan sesudah perbaikan. Catat langkah yang masih perlu dijelaskan secara lisan.

## Syarat rilis

Mulai dari **[checklist closed beta 15–30 pengguna](checklist.md)** untuk menentukan tugas berikutnya. Centang hanya lingkup yang sudah dibuktikan.

[Bukti menuju rilis](release.md) menghubungkan keputusan produk, tujuh prioritas P0, lima prioritas P1 dan urutan pilot. Gunakan bersama [B01–B13](blockers.md). Untuk peran server, Oracle adalah target origin, Tencent Jakarta direncanakan untuk [monitoring eksternal dan status](observability.md), backup kedua terenkripsi serta pekerjaan ringan. Relay lama terpisah dari Recaps.

## Bacaan lanjutan

Lihat [keputusan](decisions.md), [glosarium](glossary.md) dan [keamanan](security.md) sesuai kebutuhan. Setelah memahami alur aplikasi, lanjutkan ke [observability](observability.md), [evaluasi ASR dan RAG](asr-evaluation.md), [Oracle dan Terraform](oracle-terraform.md) serta [deployment](runbook.md#staging-dan-produksi).

Gunakan dokumen ini untuk keputusan terbaru. [Dokumen deployment lama](../deployment.md) memberi konteks historis. Ikuti nama service dari Compose dan verifikasi perintah terhadap commit yang akan dirilis. Jangan merge, deploy publik, arahkan DNS, jalankan Terraform apply atau destroy, upgrade PAYG, atau membuat resource berbayar tanpa persetujuan pemilik.
