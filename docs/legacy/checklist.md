# Checklist closed beta Recaps

**[Bukti dan pemetaan 27 Desember](handover.md#rekonsiliasi-27-desember-2026)** · [Pemeriksaan #43](https://github.com/mirzasnowy/recaps/pull/43/checks) · [Staging #22](https://github.com/mirzasnowy/recaps/issues/22). Revisi ini mencatat 20/41 setelah verifikasi latihan B07. Hitung pada SHA yang sama dengan hasil CI. Staging permanen dan akses undangan masih tertahan.

**Tahan undangan.** Target 15–30 pengguna undangan. Jumlah sesi live bersamaan ditentukan oleh pengukuran. Ini acuan kerja lintas sesi. Untuk setiap centang, simpan SHA atau bukti, lingkungan dan batas uji di [handover](handover.md). Centang lokal tidak menutup uji staging. Perbarui halaman ini dan [B01–B13](blockers.md) dalam PR terkait. [Kriteria produk, P0 dan P1](release.md) merinci skenario.

Prioritas [#37](https://github.com/mirzasnowy/recaps/issues/37). [#39](https://github.com/mirzasnowy/recaps/pull/39) `c791cbc` mengukur Small ARM dengan suara sintetis. WER campuran panjang 61,02% dan pendek 67,35% gagal. [#40](https://github.com/mirzasnowy/recaps/pull/40) `78e8887` memperbaiki pengenalan Inggris di mode mixed pada sampel manusia satu bahasa. [Uji Indonesia dan batas bukti](handover.md#prioritas-asr). Deteksi baru tetap mati. Validasi rapat campuran masih terbuka.

## 1 · Kode dan regresi

- [x] B01–B02 membatasi parser, media dan reservasi upload. Ada tes lokal untuk file besar, konfirmasi berulang, expiry dan retry hapus.
- [x] B03 membatasi body, SSE dan ekspor JSON. B04 memeriksa event, harga dan kepemilikan Stripe dengan simulasi. Billing preview nonaktif.
- [x] B05, B08, B12 memisahkan limit IP dan akun, jaringan Redis serta readiness publik. Tes aplikasi dan konfigurasi lulus di CI pada `db1185b`.
- [x] B06, B09, B11 membatasi token extension, upload Privat, cache dan lease live. Uji API, web dan ekstensi lulus pada `db1185b`.
- [x] B10 memeriksa sumber sebelum menampilkan kutipan. Regresi sintetis Q&A, ringkasan, WER dan evaluator RAG lulus lokal pada `40a4d48`.
- [ ] B01–B03 uji batas ARM, RAM, disk, upload S3 kondisional, CORS, retensi, orphan, kegagalan antara commit dan enqueue, ekspor besar dan putus koneksi.
- [ ] B04–B06 buktikan billing tertutup, pembatasan melalui Caddy, isolasi akun, expiry dan revoke saat ekstensi aktif.
- [x] B07 nonaktifkan deploy SSH lama dan wajibkan persetujuan publikasi image lewat konfigurasi repository.
- [x] B07 uji sinkronisasi SHA, backup sebelum migrasi, rollback image kompatibel dan penghentian aman jika skema berbeda. [Latihan privat #35](handover.md#latihan-rollback-terbatas) memakai skema sumber yang sama dan simulasi perbedaan di salinan. [Penguncian, backup luar host dan migrasi nyata](blockers.md) tetap terbuka.
- [ ] B08–B12 uji gangguan Redis, restart worker, lease kedaluwarsa, cache lintas profil, kebocoran data, integrasi nyata, ketepatan kutipan dan log sintetis.
- [ ] B13 build API dan web serta impor ML native lulus di CI `45c9f0e`. Verifikasi digest kandidat dan transkripsi dengan worker dan stream bersama pada host target.
- [x] Periksa CI dan CodeQL pada SHA kandidat, migrasi, dependensi, kebocoran rahasia dan lampiran. Merge memerlukan izin. [Bukti #21 `efdcefa`](handover.md#pemeriksaan-kandidat-community). Ulangi pada setiap perubahan SHA kandidat.

## 2 · Oracle dan staging

- [x] Keputusan arsitektur. Oracle Singapore sebagai origin, Tencent Jakarta untuk pemantauan eksternal, alert dan pemulihan, status/maintenance, backup kedua terenkripsi dan job ringan. Relay Caddy/NATS yang sudah ada adalah layanan terpisah.
- [x] Tanggal trial, inventory dan kuota melalui CLI Singapore. Trial berakhir 24 Januari 2027 pukul 06.59.59,999 WIB. [Rincian 401 dan jalur alternatif](oracle-terraform.md).
- [ ] [Inventaris E5 dan COST](handover.md#rekonsiliasi-27-desember-2026) sudah diperiksa. Cocokkan saldo promosi, tagihan, IAM dan biaya seluruh versi. Hasil CREDIT kosong belum memberi nilai saldo.
- [x] Terraform 1.14.5, fmt dan validate lulus. Bootstrap +1 dan workload +13 tanpa update/delete dengan input operator nyata. Bucket state dan backup privat, versioning aktif. Backend OCI dipakai.
- [ ] Buktikan penolakan akses tanpa izin, kontensi lock dua klien, pemulihan versi dan kebijakan lifecycle terkontrol. Tidak ada penghapusan otomatis.
- [x] Apply A1 terbatas menghasilkan 12 resource termasuk budget dan alarm. Nama budget diperbaiki di `bda6a26`. E5 trial terpisah di [#22](https://github.com/mirzasnowy/recaps/issues/22).
- [x] Kegagalan alokasi terbukti pada Core Instance Singapore, `500-InternalError, Out of host capacity.` Enam upaya, plan terakhir hanya +1 VM.
- [ ] E5 sementara sudah diuji privat. Verifikasi staging permanen, migrasi satu penulis dan rollback. Tenggat E5 dan boot 20 Januari 2027 pukul 12.00 WIB setelah salinan teruji dan izin penghentian. Retry A1 ditahan.
- [ ] Setelah izin DNS staging, periksa TLS, migrasi dan smoke web, API, stream, worker, DB, Redis, bucket, SMTP, upload, live, Q&A, ekspor dan penghapusan. Domain utama tetap ditahan.

## 3 · Operasi dan keselamatan pengguna

- [x] Drill PostgreSQL 16 sintetis lokal ke bucket OCI dan Tencent, checksum dan restore terpisah 500/501 baris. [Batas uji dan bukti](handover.md).
- [ ] [Runbook](runbook.md) diuji untuk deploy, rollback, backup terjadwal, enkripsi, dua tujuan, checksum, dekripsi dan restore DB terisolasi. Catat waktu pulih, kehilangan data maksimum dan pemeriksaan owner.
- [x] Timer Tencent dan audit privat, uji 12 pasang kondisi buatan. Dua email otomatis origin TEST `TCN-1225-232354` serta pengulangan setelah pengetatan policy `TCN-1225-233435` diterima dan dikonfirmasi pemilik. [Rincian](observability.md), `c42203e`.
- [ ] Buktikan pemantauan origin aktif dan alarm/pemulihan end-to-end untuk tiap jenis, termasuk Grafana ke email dan inbox Tencent. Periksa log berdasarkan request ID tanpa PII.
- [ ] Kuota menit, upload, storage, limit global dan per akun, tarif provider, alarm biaya, kondisi gagal dan penghentian pengeluaran teruji.
- [ ] Tinjau terms, privacy, kontak dukungan, subprosesor, consent rekaman, BYOK, salinan manual, retensi dan hapus akun. Uji pembatasan undangan dan penutupan pendaftaran.
- [ ] Uji perangkat nyata, aksesibilitas, pemulihan jaringan, izin mikrofon, peramban, ekstensi dan PWA offline. Tetapkan batas sesi, panduan insiden dan keputusan pemilik sebelum undangan.

## 4 · Evaluasi dan koreksi Plus

- [x] [Uji awal](asr-evaluation.md) satu WAV sintetis Inggris pada laptop dan Whisper Tiny offline di browser.
- [x] [Baseline sintetis lokal](asr-evaluation.md) pada `722b104`, `e5fd3bd` dan `e9de4ef`. WER/RTF tiga bahasa, 1 lalu 2 live dengan batch, 42 pertanyaan RAG, ringkasan dan tugas. Beberapa ambang gagal.
- [ ] Corpus peserta berizin dan validasi independen di ARM. Ukur failure mode, biaya per jam, sesi stabil, latensi akhir ucapan, klaim dan dukungan kutipan.
- [x] **Hanya Plus** untuk bantuan glosarium Cloud. API `5f0849c`, UI `abe6834`, pytest dan Edge dengan simulasi downgrade. Edit manual tetap tersedia. Perubahan baru disimpan terpisah. Mode Privat tidak disertakan.
- [ ] Retensi dan penghapusan riwayat serta uji isolasi perangkat nyata, downgrade saat sesi aktif di staging.
- [ ] Deteksi confidence rendah, kejanggalan semantik, konteks sekitar dan glossary per pengguna. Usulan JSON tervalidasi berisi segmen, waktu, sebelum/sesudah, alasan, keyakinan dan sumber. Tolak fabrikasi. Tanpa persetujuan spesifik tidak ada pengiriman eksternal. BYOK mengikuti pilihan dan biaya pengguna.
- [x] Review glosarium, diff, terima/tolak/edit dan konfirmasi massal untuk ejaan teknis berkeyakinan tinggi. Nama, angka dan tanggal ditinjau satu per satu. Tidak ada perubahan resmi sebelum konfirmasi. Uji API lokal untuk keputusan individual dan penolakan massal berisiko.
- [ ] Uji penerimaan massal sukses dari UI sampai DB staging dan konflik antarperangkat.
- [ ] Setelah konfirmasi buat versi baru, indeks ulang, proses ringkasan dan tugas, label versi Q&A, jaga timestamp. Uji lintas akun, konflik, angka, tanggal, nama, istilah, konteks lemah dan privasi. [Enam rekaman di #42](https://github.com/mirzasnowy/recaps/pull/42) membuktikan cabang Plus. Ulangi saat perubahan sudah ada di kandidat.
- [x] `e9de4ef` mengukur WER dan usulan salah pada tujuh kasus teks sintetis. Keputusan simulasi tidak mengukur perilaku pengguna.
- [ ] Ukur WER pada keluaran ASR nyata dan penerimaan oleh pengguna berizin, per kategori dan model.

## 5 · Sesudah staging stabil

- [ ] Grafana privat di Oracle, Loki terbatas, Prometheus dengan retensi sesuai headroom, Sentry tersaring, status Tencent, audit aksi sensitif dan analitik internal tanpa isi pengguna.
- [ ] Evaluasi pilot bertahap dan masukan pengguna. Billing live termasuk QRIS, OAuth tambahan, publikasi ekstensi, ASR eksternal default dan analitik eksternal tetap ditahan sampai ada bukti serta persetujuan masing-masing. Jangan deploy publik atau ubah DNS tanpa izin.
