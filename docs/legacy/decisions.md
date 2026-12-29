# Keputusan internal

| Konteks | Pilihan dan alternatif | Konsekuensi dan kapan tinjau ulang |
|---|---|---|
| Satu origin awal | Docker Compose. Kubernetes ditunda karena biaya operasional. | Ada satu host dan satu titik gagal. Tinjau jika kebutuhan HA terukur. |
| CPU ASR dan database | OCI A1 Always Free home region, 2 OCPU/12 GB. Tencent menjadi pendukung. | Kuota dan kapasitas tidak dijamin. Backup lintas host. Tinjau setelah verifikasi kapasitas/latensi dan bila SLA berubah. |
| Infrastruktur berulang | Terraform untuk jaringan, VM, disk, storage backup, budget. Hindari provisioner yang menyalin rahasia. | State privat ber-versioning dan locking. Tinjau setelah tim bertambah. |
| ASR | Browser ONNX Whisper Tiny dan server faster-whisper CPU int8. OCI Speech hanya eksperimen terpisah. | Model dipilih dari WER, RTF, latensi, privasi dan biaya. Tinjau setelah corpus pilot lulus. |
| Akses | Closed beta dulu. FakeASR dan fixture hanya dev/QA. | Tampilan produksi jujur ketika fitur belum tersedia. Tinjau setelah semua bukti P0 dan smoke. |
| Privasi | Persetujuan sebelum rekam. Mode Privat default lokal dan dapat dipakai tanpa akun. | Penghapusan data browser bisa menghapus catatan. Salinan cloud opsional dengan konfirmasi. Tinjau saat kebijakan retensi berubah. |
| Model sendiri | BYOK terpisah untuk audio dan teks. | Provider, biaya dan akses jaringan ditanggung pengguna. Tinjau untuk provider yang tidak mendukung CORS. |
| Extension | Batas 30 hari, tiga token aktif, pencabutan, catatan pemakaian terakhir dan akses live terbatas. | Uji ulang B06 pada ekstensi terpasang ketika kontrak endpoint berubah. |
| Pemulihan | Dump Postgres privat di luar VM dan salinan kedua terenkripsi di Tencent. Audio tunduk retensi, bukan backup DB. | Latihan restore, ukur kelengkapan serta waktu. Tinjau per kebijakan retensi. |
| Pembayaran | Billing off sampai verifikasi live, budget internal dan kontrol provider lulus. | Trial hanya eksperimen yang disetujui. Kuota internal berbasis estimasi, bukan jaminan invoice. |

Bukti konteks produk [ADR Community](../adr/008-community-and-cloud.md), [ADR Mode Privat](../adr/006-mode-privat.md), [ADR retensi audio](../adr/005-audio-tidak-dibackup.md), [wiring ASR](../../apps/api/app/services/asr/engines.py) dan [batas biaya](../../apps/api/app/services/llm/budget.py).
