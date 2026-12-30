# Gerbang rilis label pembicara

Cakupan awal adalah unggahan rapat mono berbahasa Indonesia, Inggris dan campuran dengan dua sampai enam pembicara, durasi dua detik sampai 30 menit. Nama tetap lokal per rapat. Gunakan hasil ini untuk memutuskan kesiapan PR 98. Angka berikut adalah batas produk yang ditetapkan sebelum memilih hasil eksperimen, dengan metode pengukuran mengikuti standar evaluasi diarization.

## Data dan protokol

- Gunakan 50 kasus audit saat ini untuk diagnosis dan tuning. Hasil pengembangan tidak dapat meluluskan rilis. Kelompokkan menurut sesi dan pembicara pada saat memisahkan data. Cuplikan dari sesi yang sama tidak boleh tersebar ke uji akhir.
- Bekukan minimal 60 rapat manusia untuk uji akhir, minimal 20 untuk setiap kelompok Indonesia, Inggris dan bilingual alami. Sertakan sedikitnya 20 kondisi ucapan bertumpang tindih, 15 rapat dengan empat sampai enam orang, 10 kondisi mik jauh atau berisik, serta 10 rapat berdurasi 15 sampai 30 menit. Satu rapat boleh memenuhi beberapa kondisi. Pisahkan laporan sintetis, rakitan bilingual, dan referensi aktivitas kanal.
- Acuan akhir memerlukan waktu dan ID anonim per pembicara, label tumpang tindih, serta teks berwaktu pembicara. Dua peninjau menyelesaikan ketidaksepakatan pada minimal 20% sampel. Simpan versi manifest, hash audio yang dinormalisasi, asal acuan dan lisensi. Hindari audio dan data identitas di Git atau Mem0.
- Bekukan model, konfigurasi dan SHA sebelum uji akhir. Jalankan pembanding dan kandidat pada PCM yang sama, dalam run yang sama. Samakan checksum antarrun bila mengutip hasil lama. Publikasikan hasil per kasus, jumlah dan cakupan setiap kelompok, DER gabungan, P90 per rapat, JER, selisih jumlah orang, kesalahan saat overlap, serta komponen ucapan hilang, palsu, dan salah atribusi. Sertakan interval bootstrap per rapat untuk perbandingan kualitas.
- DER utama mengikuti konvensi DIHARD dengan overlap dan toleransi batas nol. DER dengan collar 250 ms hanya sebagai diagnostik. Pemetaan untuk DER memaksimalkan perpotongan durasi. JER mencocokkan speaker menggunakan IoU dan meratakan pembicara. Lihat [rencana evaluasi DIHARD III](https://dihardchallenge.github.io/dihard3/docs/third_dihard_eval_plan_v1.2.pdf#page=5) dan [dscore](https://github.com/nryant/dscore). Uji kesetaraan scorer pada fixture acuan sebelum rilis.

## Batas lulus

| Aspek | Batas |
| --- | --- |
| DER, penuh dan dengan overlap | ≤18% gabungan dan ≤25% pada masing-masing bahasa |
| DER P90 per rapat | ≤35% di setiap kelompok bahasa |
| JER | ≤35% gabungan dan ≤45% per bahasa |
| Jumlah pembicara | ≥80% tepat gabungan, ≥70% per bahasa, dan selisih rata-rata ≤0,35 orang |
| Pembicara dengan total bicara 0,5–5 detik | ≥80% ditemukan dengan minimal setengah durasi acuan dicocokkan ke label yang sama |
| DER khusus interval overlap | ≤40% dan tidak memburuk lebih dari 2 poin persentase dari pembanding |
| Kata dan pembicara | Ukur WER tanpa speaker dan tcpWER dengan acuan kata berwaktu. Selisih tcpWER terhadap tolok ukur tcpWER dengan speaker oracle ≤7 poin persentase gabungan dan ≤10 per bahasa. WER kandidat maksimal 1 poin persentase lebih tinggi dari ASR tanpa diarization. |
| Label pada kata yang bisa dipasangkan | ≥95% benar pada kata non-overlap yang cocok dengan acuan, dengan ≥95% cakupan label dan laporan terpisah untuk overlap. Kata yang hilang masuk WER. |
| Waktu, memori, kegagalan | Pada 1 vCPU dan batas 2,3 GiB RAM, P95 rasio waktu proses terhadap durasi ≤0,40 untuk diarization dan ≤1,0 untuk jalur unggah. Tidak ada OOM atau crash. Uji edge 2 detik, 30 menit, mono/stereo, interupsi, tanpa suara dan file rusak. |
| Integrasi | CI hijau. Periksa teks dan timestamp tetap utuh saat model opsional hilang/gagal, nama mengikuti satu rapat, ekspor dan sitasi sesuai, dan isolasi akun. Uji di lab sebelum operator memutuskan tinjauan staging. |

Tekan trade-off terhadap pembanding per bahasa, suasana, durasi, dan jumlah orang. Satu metrik lulus tidak menggantikan yang lain. Simpan konfigurasi feature flag dalam keadaan nonaktif sampai gerbang dan izin operasional terpenuhi. Skor end-to-end berdasarkan interval segmen lama tetap dicatat sebagai diagnostik. Skor itu memasukkan kehilangan ucapan dan perbedaan cakupan timestamp, sehingga dipisahkan dari DER mentah dan penilaian kata.

## Manifest uji akhir

Sebelum menetapkan set uji, cocokkan sumber dengan daftar data latih model dasar dan pengembangan Recaps. [NVIDIA](https://huggingface.co/nvidia/Nemotron-3-Diarization#training-and-evaluation-datasets) mencantumkan seluruh ICSI untuk pelatihan Nemotron. Semua 24 rapat ICSI dikeluarkan dari uji independen untuk model tersebut. Inventaris ICSI hanya untuk diagnostik. [Protokol transfer](speaker-transfer-v1.md) menetapkan kelompok uji terpisah. Uji transfer belum menggantikan audit rilis.

Jalankan `python -B eval/asr/speaker_holdout.py /path/private/manifest.json`. Manifest JSON versi 1 memiliki daftar `holdout` dan objek `development` dengan daftar `session_groups` dan `speaker_pools`. Setiap kasus memiliki ID, `language` (`id`, `en`, atau `mixed`), `speech` (`natural`), `condition`, `source_uri`, `license`, `reference_kind` (`human`), dan kelompok sesi serta pembicara anonim. Sertakan jalur relatif `audio`, `rttm`, `stm` dengan SHA-256 untuk masing-masing berkas. Isi `review` dengan `independently-reviewed` setelah peninjau kedua memeriksa anotasi. Catatan tertinjau membutuhkan bukti peninjauan dari sumber atau operator.

Referensi STM dan RTTM memakai ID kasus dan label pembicara yang sama. Setiap kasus berisi satu rapat tanpa sesi yang dipakai ulang di holdout. Hitungan contoh overlap memerlukan tumpang tindih sedikitnya satu detik. Validator memeriksa data dan cakupan. Skor kualitas, resource, CI dan integrasi tetap harus dilaporkan dari hasil ukur.

Maleo Short 1.5H menyediakan audio Indonesia alami dan RTTM manual. Gunakan `speaker_maleo_language.py` untuk menentukan urutan peninjauan 45 klip podcast berdasarkan petunjuk bahasa. Batas durasi dan kepercayaan model bisa melewatkan sisipan bahasa pendek. Konfirmasi Indonesia dan Inggris lewat pendengaran pada audio asli dan tandai waktunya sebelum mengukur hasil sebagai bilingual. Tambahkan STM hasil peninjauan manusia untuk skor kata. Semua 45 klip podcast sudah pernah dipakai untuk pengembangan atau validasi pendekatan pembicara, jadi klip ini tidak memenuhi pemisahan data uji akhir. [Maleo Short 1.5H](https://huggingface.co/datasets/maleo-ai/maleo-short-1.5H).

Hari Minggoean menyediakan monolog Indonesia dengan alih kode Inggris dan Jawa, serta transkrip berwaktu yang ditinjau manusia. Kolom yang didokumentasikan memuat nama file, waktu dan teks. Akses unduhan memerlukan persetujuan di Mozilla Data Collective. Gunakan sebagai sumber evaluasi ASR setelah akses tersedia dan bahasa setiap segmen yang dinilai dikonfirmasi. Untuk gate diarization, sumber memerlukan rekaman multi-pembicara dengan acuan siapa bicara kapan. [Podcast Hari Minggoean](https://datacollective.mozillafoundation.org/datasets/cmhlvswz200fio007c7szypw8).

Untuk menyiapkan calon kelompok Inggris, gunakan `speaker_icsi_references.py` dengan ID rapat dan jendela yang ditentukan sebelum pengujian model. Skrip menghasilkan RTTM dan STM anonim dari anotasi ICSI serta mencatat hash, jumlah label dan overlap. Pilih hanya pasangan referensi yang konsisten dengan cakupan rilis. Verifikasi PCM, kecocokan waktu dan peninjauan terpisah sebelum memasukkannya ke manifest. Jangan commit audio atau isi anotasi. [Sumber dan lisensi ICSI](https://groups.inf.ed.ac.uk/ami/icsi/download/).

Jalankan `python -B eval/asr/speaker_quality_gate.py /path/private/manifest.json /path/private/results` untuk memeriksa kualitas diarization mentah. Tambahkan objek `frozen` ke manifest dengan `commit`, `model_sha256` dan `configuration_sha256`. Setiap baris berkas JSONL memuat nilai yang sama, `manifest_sha256`, ID dan bahasa kasus, `audio_sha256`, `rttm_sha256`, serta hasil `speaker_scores.score` pada `score` dan `control`. Comparator memakai acuan yang sama. Kode keluar 1 menandakan batas kualitas mentah gagal. Keputusan rilis tetap memerlukan skor kata, resource dan uji integrasi.

Jalankan `python -B eval/asr/speaker_release_audit.py /path/private/manifest.json /path/private/results /path/private/integration.json` untuk menggabungkan hasil pengukuran. Setiap baris kasus juga memuat `stm_sha256` dan `words` dengan dua pasangan hasil `score_words`, yaitu `text` untuk `baseline` dan `candidate` serta `speaker` untuk `candidate` dan `oracle`. Isi `words.nonoverlap` dan `words.overlap` dengan hitungan `eligible_words`, `matched_exact_words`, `matched_with_label` dan `matched_with_correct_label` dari pasangan kata berwaktu.

Isi `resource` per kasus dengan `audio_seconds`, `diarization_seconds`, `upload_seconds`, `cpu_max`, `memory_limit_bytes`, `peak_bytes`, `oom`, `oom_kill` dan `exit_code`. Batas kontainer pada audit adalah 2.300 MiB dan satu CPU. Berkas integrasi memakai hash manifest, SHA Git, hash model dan konfigurasi yang sama. Setiap pemeriksaan di objek `checks` memuat `result` dan rujukan bukti `evidence`. Rujukan harus diperiksa operator terhadap hasil uji asli. Kode verifikasi menggabungkan dan memeriksa konsistensi catatan. Ia tidak menggantikan eksekusi di lab atau peninjauan manusia.
