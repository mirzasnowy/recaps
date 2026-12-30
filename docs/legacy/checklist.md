# Checklist closed beta Recaps

**32 dari 51 butir memiliki bukti, 19 masih terbuka.** Gunakan [checklist #43](https://github.com/mirzasnowy/recaps/blob/docs/review-community-candidate/docs/legacy/checklist.md) dan [CI pada head yang sama](https://github.com/mirzasnowy/recaps/pull/43/checks) sebagai acuan. [Jejak setiap butir](handover.md#pemetaan-draf-lokal) menjelaskan perubahan cakupan. Setiap centang berlaku untuk lingkungan dan revisi yang disebutkan.

[Butir 30 lulus pada kandidat E5 privat](handover.md#uji-terpisah-keempat-detektor). Masing-masing detektor firing dan resolved dari output kolektor. Bukti terpisah mencakup kedua email yang diterima pemilik, inbox probe Tencent, request ID di Loki dan receipt backup serta biaya terjadwal.

[Cadangan dua target](handover.md#backup-dua-target-kandidat) dipulihkan secara terpisah di Tencent. [Pemulihan objek audio uji](handover.md#pemulihan-kandidat-dari-arsip-privat) juga lulus di E5. Bukti pemulihan ini terikat pada latihan dan kandidat yang disebutkan.

[PR #52](https://github.com/mirzasnowy/recaps/pull/52) sudah masuk ke main melalui squash [`0091fbe`](https://github.com/mirzasnowy/recaps/commit/0091fbe0387797a43e0cff470aad8d1e097402fd) dengan [tag `release-0091fbe`](https://github.com/mirzasnowy/recaps/tree/release-0091fbe). Staging tetap memakai `2888193f1f731c5e58ec79bab4ae7570b4efa028` dengan isi Git yang identik. [Status rilis dan evaluasi pembicara](handover.md#rilis-git-dan-evaluasi-pembicara) mencatat izin pemilik. Retest iPhone belum dikonfirmasi. [PR #98](https://github.com/mirzasnowy/recaps/pull/98) masih draf dan belum aktif.

Audit berpasangan 50 kasus pada draf #98 menurunkan DER 45,16% ke 24,00% dan JER 53,05% ke 49,94%. Jumlah pembicara tepat 10 ke 16 kasus. DER setelah Whisper masih 55,04% pada 12 kasus. Speaker separation masih dinonaktifkan. [Lihat gerbang uji akhir](handover.md#audit-pembicara-50-kasus).

Uji unggah pembicara pada draf #104 dan #106 sudah mengukur kasus Indonesia dan Inggris. Kasus bilingual sintetis masih salah hitung, dan acuan bilingual alami belum memenuhi gerbang. [Bukti terbaru](handover.md#uji-pemotongan-rapat-dan-label-pembicara).

Audit publik 31 Des mengonfirmasi penumpukan sesi dari source dan celah validasi storage. PR terpisah [#100](https://github.com/mirzasnowy/recaps/pull/100), [#101](https://github.com/mirzasnowy/recaps/pull/101) dan [#103](https://github.com/mirzasnowy/recaps/pull/103) menarget kandidat yang dipulihkan pada `2888193`. Staging privat **BELUM TERUJI**. Rotasi pembicara membaik pada rapat Inggris, memburuk pada klip Indonesia. Fitur tetap mati. [Bukti dan batas](handover.md#uji-pemotongan-rapat-dan-label-pembicara).

**Staging kandidat #52 dapat diakses dari internet.** [Staging publik terbatas](handover.md#staging-publik-kandidat-52) memakai HTTPS valid di apex dan redirect dari www. Runtime aplikasi, undangan dan keputusan rilis dilacak melalui [issue #22](https://github.com/mirzasnowy/recaps/issues/22) dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52).

**Undangan masih ditahan.** [Staging #22](https://github.com/mirzasnowy/recaps/issues/22) memerlukan alur lengkap, layanan nyata, keamanan, perangkat dan pemulihan. Target pilot 15–30 pengguna. Kapasitas live menunggu pengukuran. Lihat [bukti dan batas](handover.md#rekonsiliasi-27-desember-2026), [blocker](blockers.md) dan [kriteria rilis](release.md).

## 1 · Kode dan regresi

- [x] B01–B02 membatasi parser, media dan reservasi upload. Ada tes lokal untuk file besar, konfirmasi berulang, expiry dan retry hapus.
- [x] B03 membatasi body, SSE dan ekspor JSON. B04 memeriksa event, harga dan kepemilikan Stripe dengan simulasi. Billing preview nonaktif.
- [x] B05, B08, B12 memisahkan limit IP dan akun, jaringan Redis serta readiness publik. Tes aplikasi dan konfigurasi lulus di CI pada `db1185b`.
- [x] B06, B09, B11 membatasi token extension, upload Privat, cache dan lease live. Uji API, web dan ekstensi lulus pada `db1185b`.
- [x] B10 memeriksa sumber sebelum menampilkan kutipan. Regresi sintetis Q&A, ringkasan, WER dan evaluator RAG lulus lokal pada `40a4d48`.
- [ ] B01–B03 uji batas ARM, RAM, disk, upload S3 kondisional, CORS, retensi, orphan, kegagalan antara commit dan enqueue, ekspor besar dan putus koneksi.
- [ ] B04–B06 buktikan billing tertutup, pembatasan melalui Caddy, isolasi akun, expiry dan revoke saat ekstensi aktif.
- [x] B07 nonaktifkan deploy SSH lama dan wajibkan persetujuan publikasi image lewat konfigurasi repository.
- [x] B07 [latihan E5 #35](handover.md#latihan-rollback-terbatas) dari `45c9f0e` ke `a2e018b` dan kembali. Checksum, backup sebelum migrasi, restore terpisah, penolakan skema dan rollback API, stream serta worker lulus.
- [ ] B07 uji penguncian deploy, backup luar host, migrasi yang mengubah skema, rollback web dan penyimpanan objek di staging permanen.
- [ ] B08–B12 uji gangguan Redis, restart worker, lease kedaluwarsa, cache lintas profil, kebocoran data, integrasi nyata, ketepatan kutipan dan log sintetis.
- [x] B13 bagian CI di `45c9f0e`. Build API dan web pada runner x64 dan ARM64, impor ML native, migrasi, health dan job RQ lulus tanpa publikasi.
- [ ] B13 buktikan digest kandidat per arsitektur, transkripsi nyata, worker bersama stream dan kapasitas di host target. Smoke CI memakai storage lokal.
- [x] Periksa CI dan CodeQL pada SHA kandidat, migrasi, dependensi, kebocoran rahasia dan lampiran. Merge memerlukan izin. [Bukti #21 `efdcefa`](handover.md#pemeriksaan-kandidat-community). Ulangi pada setiap perubahan SHA kandidat.

## 2 · Oracle dan staging

- [x] Keputusan arsitektur. Oracle Singapore sebagai origin, Tencent Jakarta untuk pemantauan eksternal, alert dan pemulihan, status/maintenance, backup kedua terenkripsi dan job ringan. Relay Caddy/NATS yang sudah ada adalah layanan terpisah.
- [x] Tanggal trial, inventory dan kuota melalui CLI Singapore. Trial berakhir 24 Januari 2027 pukul 06.59.59,999 WIB. [Rincian 401 dan jalur alternatif](oracle-terraform.md).
- [ ] Cocokkan saldo sesudah E5, tagihan, IAM state dan biaya semua versi. [Audit 27 Desember](handover.md#rekonsiliasi-27-desember-2026) mencatat Compute SGD 1,589276358944, Block Storage SGD 0. Saldo promosi belum terverifikasi.
- [x] Terraform 1.14.5, fmt dan validate lulus. Bootstrap +1 dan workload +13 tanpa update/delete dengan input operator nyata. Bucket state dan backup privat, versioning aktif. Backend OCI dipakai.
- [ ] Buktikan penolakan akses tanpa izin, kontensi lock dua klien, pemulihan versi dan kebijakan lifecycle terkontrol. Tidak ada penghapusan otomatis.
- [x] Workload A1 memiliki 12 resource termasuk budget dan alarm. Nama budget diperbaiki di `bda6a26`. Beberapa percobaan +1 VM A1 gagal dengan `Out of host capacity`. Scheduler retry A1 teramati nonaktif pada 26 Desember. Jangan mengulang apply dari catatan lama.
- [x] E5 trial terpisah (`61bd190`, [issue #22](https://github.com/mirzasnowy/recaps/issues/22)). Pembuatan VM, SSH operator, Docker dan Compose pernah dibuktikan. [Batas akses dan tenggat](handover.md#rekonsiliasi-27-desember-2026).
- [x] [Uji privat E5](handover.md#bukti-uji-per-lingkungan) memeriksa inventaris, SSH, aturan masuk dan Buildx. Build API dan web amd64 `45c9f0e`, web dan health API/stream lulus terisolasi.
- [x] [Uji privat gabungan #23–26](handover.md#bukti-uji-per-lingkungan) pada E5 tree `008cb6d`. Dua model hanya-baca, ONNX kueri dan 17 dokumen, inferensi readiness, Whisper sintetis, pendaftaran email ditolak 403. CI tiap PR 6/6. Belum merge.
- [x] [Overlay privat E5 #22](handover.md#sesi-privat-22-pada-27-desember) dengan [#45](https://github.com/mirzasnowy/recaps/pull/45) `2e957ac`. Readiness produksi, pendaftaran tertutup dari UI sampai DB, TLS privat, pembatasan akses akun, storage privat dan penghentian stack terverifikasi. Staging publik terbatas masih menunggu butir 26.
- [ ] Siapkan migrasi satu penulis dan rollback menuju A1 atau alternatif GCP/AWS. Setelah salinan terbukti pulih dan ada izin, hapus E5 beserta boot paling lambat **20 Januari 2027 pukul 12.00 WIB**. Cek kembali inventaris serta biaya.
- [ ] Setelah izin DNS staging, periksa TLS, migrasi dan smoke web, API, stream, worker, DB, Redis, bucket, SMTP, upload, live, Q&A, ekspor dan penghapusan. Domain utama tetap ditahan.

## 3 · Operasi dan keselamatan pengguna

- [x] Drill PostgreSQL 16 sintetis lokal ke bucket OCI dan Tencent, checksum dan restore terpisah 500/501 baris. [Batas uji dan bukti](handover.md).
- [x] Butir 28. [Latihan terjadwal E5](handover.md#butir-28-pemulihan-luar-host) memakai [#50](https://github.com/mirzasnowy/recaps/pull/50) `596a68d`. Dua salinan terenkripsi di OCI dan Tencent dipulihkan secara terpisah di luar origin. SHA-256, penolakan kunci salah, isi, relasi pemilik dan smoke API cocok. RTO dan RPO diukur untuk latihan QA. Timer berulang origin permanen masih menunggu validasi sebelum rilis.
- [x] Timer Tencent dan audit privat, uji 12 pasang kondisi buatan. Dua email otomatis origin TEST `TCN-1225-232354` serta pengulangan setelah pengetatan policy `TCN-1225-233435` diterima dan dikonfirmasi pemilik. [Rincian](observability.md), `c42203e`.
- [x] Butir 30. Kandidat `876a7ef` di E5 privat memiliki request ID di Loki, koleksi setelah SSH ditutup, dan receipt backup serta biaya terjadwal. Tencent mencatat alarm dan pemulihan jalur langsung. [Empat detektor](handover.md#uji-terpisah-keempat-detektor) firing dan resolved masing-masing dari kolektor. Pemilik menerima satu pasangan email dengan empat sinyal melalui [uji notifikasi terpisah](handover.md#biaya-dan-probe-mandiri-kandidat).
- [ ] Kuota menit, upload, storage, limit global dan per akun, tarif provider, alarm biaya, kondisi gagal dan penghentian pengeluaran teruji.
- [ ] Tinjau terms, privacy, kontak dukungan, subprosesor, consent rekaman, BYOK, salinan manual, retensi dan hapus akun. Uji pembatasan undangan dan penutupan pendaftaran.
- [ ] Uji perangkat nyata, aksesibilitas, pemulihan jaringan, izin mikrofon, peramban, ekstensi dan PWA offline. Tetapkan batas sesi, panduan insiden dan keputusan pemilik sebelum undangan.

## 4 · Evaluasi dan koreksi Plus

[Prioritas #37](https://github.com/mirzasnowy/recaps/issues/37) menunggu percakapan campuran berizin dan pengukuran ARM. [Baseline, mode mixed dan batas uji](handover.md#prioritas-asr).

- [x] [Uji awal](asr-evaluation.md) satu WAV sintetis Inggris pada laptop dan Whisper Tiny offline di browser.
- [x] [Baseline sintetis lokal](asr-evaluation.md) pada `722b104`, `e5fd3bd` dan `e9de4ef`. WER/RTF tiga bahasa, 1 lalu 2 live dengan batch, 42 pertanyaan RAG, ringkasan dan tugas. Beberapa ambang gagal.
- [x] [Regresi RAG](handover.md#bukti-uji-per-lingkungan) sesudah `088ca46` diulang lokal pada `45c9f0e` dan `287a8b9`. Tiga tes lulus dengan 42 soal sintetis. Kualitas semantik independen masih terbuka.
- [x] [Runtime ARM #32](https://github.com/mirzasnowy/recaps/actions/runs/51948710466/job/160615494675) `4b08618`, Whisper Base int8, 10 klip sintetis di ARM64 native. WER Indonesia 54,50% dan campuran 50,49% gagal ambang. Inggris 1,82% lulus.
- [ ] Corpus peserta berizin dan validasi independen di ARM. Ukur failure mode, biaya per jam, sesi stabil, latensi akhir ucapan, klaim dan dukungan kutipan.
- [x] **Hanya Plus** untuk bantuan glosarium Cloud. API `5f0849c`, UI `abe6834`, pytest dan Edge dengan simulasi downgrade. Edit manual tetap tersedia. Perubahan baru disimpan terpisah. Mode Privat tidak disertakan.
- [ ] Verifikasi retensi terjadwal dan isolasi pada perangkat fisik serta ulangi downgrade di staging permanen.
- [ ] Deteksi confidence rendah, kejanggalan semantik, konteks sekitar dan glossary per pengguna. Usulan JSON tervalidasi berisi segmen, waktu, sebelum/sesudah, alasan, keyakinan dan sumber. Tolak fabrikasi. Tanpa persetujuan spesifik tidak ada pengiriman eksternal. BYOK mengikuti pilihan dan biaya pengguna.
- [x] Review glosarium, diff, terima/tolak/edit dan konfirmasi massal untuk ejaan teknis berkeyakinan tinggi. Nama, angka dan tanggal ditinjau satu per satu. Tidak ada perubahan resmi sebelum konfirmasi. Uji API lokal untuk keputusan individual dan penolakan massal berisiko.
- [x] [Regresi API lokal #27](https://github.com/mirzasnowy/recaps/pull/27) `82ad6e0` untuk penerimaan serentak dua ejaan teknis, versi, indeks, waktu dan isolasi akun. CI 6/6.
- [x] [Uji Plus #36](https://github.com/mirzasnowy/recaps/pull/36) pada `a2e018b`. Whisper Small, persetujuan massal dari Edge ke PostgreSQL E5, konflik dua sesi, downgrade aktif dan penghapusan riwayat lulus dengan data sintetis.
- [ ] Ulangi konflik penerimaan massal pada dua perangkat fisik dengan konfigurasi produksi.
- [x] [Versi sitasi Q&A #30](https://github.com/mirzasnowy/recaps/pull/30) `992913a`. Uji edit setelah pencarian, ekspor dan label pascarapat. CI 6/6.
- [x] [Konfirmasi Plus #42](https://github.com/mirzasnowy/recaps/blob/53d201a313e31d9fdb4b0dc735f98418faf02f25/docs/legacy/handover.md#konfirmasi-plus-dengan-rekaman-manusia) `53d201a`. Enam rekaman manusia lokal menguji versi baru, indeks ulang, ringkasan dan tugas, label versi Q&A serta timestamp. Cakupan lintas akun, konflik, angka, tanggal, nama, istilah, konteks lemah dan privasi. Integrasi ke kandidat masih tertunda.
- [x] `e9de4ef` mengukur WER dan usulan salah pada tujuh kasus teks sintetis. Keputusan simulasi tidak mengukur perilaku pengguna.
- [ ] Ukur WER pada keluaran ASR nyata dan penerimaan oleh pengguna berizin, per kategori dan model.

## 5 · Sesudah staging stabil

- [ ] Grafana privat di Oracle, Loki terbatas, Prometheus dengan retensi sesuai headroom, Sentry tersaring, status Tencent, audit aksi sensitif dan analitik internal tanpa isi pengguna.
- [ ] Evaluasi pilot bertahap dan masukan pengguna. Billing live termasuk QRIS, OAuth tambahan, publikasi ekstensi, ASR eksternal default dan analitik eksternal tetap ditahan sampai ada bukti serta persetujuan masing-masing. Jangan deploy publik atau ubah DNS tanpa izin.
