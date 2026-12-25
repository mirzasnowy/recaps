# Checklist closed beta Recaps

**Tahan undangan.** Target 15–30 pengguna undangan. Jumlah sesi live bersamaan ditentukan oleh pengukuran. Ini acuan kerja lintas sesi. Untuk setiap centang, simpan SHA atau bukti, lingkungan dan batas uji di [handover](handover.md). Centang lokal tidak menutup uji staging. Perbarui halaman ini dan [B01–B13](blockers.md) dalam PR terkait. [Kriteria produk, P0 dan P1](release.md) merinci skenario.

## 1 · Kode dan regresi

- [x] B01–B02 membatasi parser, media dan reservasi upload. Ada tes lokal untuk file besar, konfirmasi berulang, expiry dan retry hapus.
- [x] B03 membatasi body, SSE dan ekspor JSON. B04 memeriksa event, harga dan kepemilikan Stripe dengan simulasi. Billing preview nonaktif.
- [x] B05, B08, B12 memisahkan limit IP dan akun, jaringan Redis serta readiness publik. Tes aplikasi dan konfigurasi lulus di CI pada `db1185b`.
- [x] B06, B09, B11 membatasi token extension, upload Privat, cache dan lease live. Uji API, web dan ekstensi lulus pada `db1185b`.
- [x] B10 memeriksa sumber sebelum menampilkan kutipan. Regresi sintetis Q&A, ringkasan, WER dan evaluator RAG lulus lokal pada `40a4d48`.
- [ ] B01–B03 uji batas ARM, RAM, disk, upload S3 kondisional, CORS, retensi, orphan, kegagalan antara commit dan enqueue, ekspor besar dan putus koneksi.
- [ ] B04–B06 buktikan billing tertutup, pembatasan melalui Caddy, isolasi akun, expiry dan revoke saat ekstensi aktif.
- [x] B07 nonaktifkan deploy SSH lama dan wajibkan persetujuan publikasi image lewat konfigurasi repository.
- [ ] B07 uji sinkronisasi SHA, backup sebelum migrasi, rollback image kompatibel dan penghentian aman jika skema berbeda.
- [ ] B08–B12 uji gangguan Redis, restart worker, lease kedaluwarsa, cache lintas profil, kebocoran data, integrasi nyata, ketepatan kutipan dan log sintetis.
- [ ] B13 buktikan image API dan web amd64/arm64 serta runtime ML native di ARM.
- [ ] Periksa CI dan CodeQL pada SHA kandidat, migrasi, dependensi, kebocoran rahasia dan lampiran. Merge memerlukan izin.

## 2 · Oracle dan staging

- [x] Keputusan arsitektur. Oracle Singapore sebagai origin, Tencent Jakarta untuk pemantauan eksternal, alert dan pemulihan, status/maintenance, backup kedua terenkripsi dan job ringan. Relay Caddy/NATS yang sudah ada adalah layanan terpisah.
- [x] Inventaris CLI baca-saja di Singapore. Home region READY. Belum ditemukan origin, disk, jaringan atau bucket Recaps. Kuota A1 tersedia di API.
- [ ] Verifikasi tanggal trial, harga, pemakaian bulanan dan total biaya sebelum permintaan apply.
- [x] [Terraform pratinjau](oracle-terraform.md) lulus fmt, validate dan plan. Bootstrap state +1, workload +13, tidak ada update/delete. Input operator contoh, tanpa backend aktif.
- [ ] Setelah bootstrap disetujui dan selesai, verifikasi locking, IAM dan biaya, lalu ulangi plan dengan kunci publik, alamat operator dan penerima alarm sebenarnya.
- [ ] **Berhenti sebelum apply.** Persetujuan pemilik untuk bootstrap state dan apply berdasarkan plan. Jangan upgrade PAYG. Kredit trial hanya untuk eksperimen terpisah dengan izin dan tanggal hapus.
- [ ] Setelah izin, buktikan alokasi A1 atau catat error kapasitas aktual. Periksa biaya, hardening SSH/firewall, disk dan Docker.
- [ ] Setelah izin DNS staging, periksa TLS, migrasi dan smoke web, API, stream, worker, DB, Redis, bucket, SMTP, upload, live, Q&A, ekspor dan penghapusan. Domain utama tetap ditahan.

## 3 · Operasi dan keselamatan pengguna

- [x] [Drill PostgreSQL QA](handover.md) dan backup/restore sintetis di CI. Belum ada bukti salinan luar VM.
- [ ] [Runbook](runbook.md) diuji untuk deploy, rollback, backup terjadwal, enkripsi, dua tujuan, checksum, dekripsi dan restore DB terisolasi. Catat waktu pulih, kehilangan data maksimum dan pemeriksaan owner.
- [ ] [Alert dan pemulihan](observability.md) benar-benar diterima untuk origin, disk, RAM, backup, worker/backlog, 5xx, TLS dan anggaran LLM. Periksa log berdasarkan request ID tanpa PII.
- [ ] Kuota menit, upload, storage, limit global dan per akun, tarif provider, alarm biaya, kondisi gagal dan penghentian pengeluaran teruji.
- [ ] Tinjau terms, privacy, kontak dukungan, subprosesor, consent rekaman, BYOK, salinan manual, retensi dan hapus akun. Uji pembatasan undangan dan penutupan pendaftaran.
- [ ] Uji perangkat nyata, aksesibilitas, pemulihan jaringan, izin mikrofon, peramban, ekstensi dan PWA offline. Tetapkan batas sesi, panduan insiden dan keputusan pemilik sebelum undangan.

## 4 · Evaluasi dan koreksi Plus

- [x] [Uji awal](asr-evaluation.md) satu WAV sintetis Inggris pada laptop dan Whisper Tiny offline di browser.
- [ ] Corpus berizin ID/EN/campuran. Ukur WER dan RTF, latensi akhir ucapan p50/p95, satu live dengan batch lalu naik bertahap, penolakan, kutipan, ringkasan, tugas dan failure mode.
- [ ] **Hanya Plus.** Batasi API dan UI usulan koreksi, termasuk setelah downgrade. Pertahankan edit manual biasa. Simpan ASR asli, versi dan provenance terpisah. Mode Privat tetap lokal.
- [ ] Deteksi confidence rendah, kejanggalan semantik, konteks sekitar dan glossary per pengguna. Usulan JSON tervalidasi berisi segmen, waktu, sebelum/sesudah, alasan, keyakinan dan sumber. Tolak fabrikasi. Tanpa persetujuan spesifik tidak ada pengiriman eksternal. BYOK mengikuti pilihan dan biaya pengguna.
- [ ] Review diff, terima, tolak, edit dan terima massal setelah meninjau hanya yang aman. Usulan kebijakan awal mengecualikan nama, angka dan tanggal dari penerimaan massal. Tanpa konfirmasi versi resmi tetap.
- [ ] Setelah konfirmasi buat versi baru, indeks ulang, proses ringkasan dan tugas, label versi Q&A, jaga timestamp. Uji lintas akun, konflik, angka, tanggal, nama, istilah, konteks lemah dan privasi.
- [ ] Bandingkan WER sebelum/sesudah pada corpus sama, tingkat koreksi salah dan penerimaan pengguna. Pisahkan hasil per kategori dan model.

## 5 · Sesudah staging stabil

- [ ] Grafana privat di Oracle, Loki terbatas, Prometheus dengan retensi sesuai headroom, Sentry tersaring, status Tencent, audit aksi sensitif dan analitik internal tanpa isi pengguna.
- [ ] Evaluasi pilot bertahap dan masukan pengguna. Billing live termasuk QRIS, OAuth tambahan, publikasi ekstensi, ASR eksternal default dan analitik eksternal tetap ditahan sampai ada bukti serta persetujuan masing-masing. Jangan deploy publik atau ubah DNS tanpa izin.
