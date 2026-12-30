# Serah terima

## Acuan 51 butir

Gunakan satu [checklist beta di #43](checklist.md). Dari 51 butir, 32 memiliki bukti dan 19 masih terbuka. Perubahan terakhir adalah [butir 30](#uji-terpisah-keempat-detektor), lulus pada kandidat `876a7ef` di E5 privat. [Pemetaan](#pemetaan-draf-lokal) menjaga jejak setiap butir. [Staging publik kandidat #52](#staging-publik-kandidat-52) sudah dapat diakses dari internet. Lanjutkan [gerbang P0 rilis](release.md#p0-sebelum-publik) di [issue #22](https://github.com/mirzasnowy/recaps/issues/22) dengan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52).

Bagian bertanggal di bawah mencatat kondisi saat diuji. Status saat ini ada di [uji pemotongan rapat dan label pembicara](#uji-pemotongan-rapat-dan-label-pembicara). Hasil historis yang menyebut uji menunggu sudah digantikan jika ada bukti lebih baru.

### Uji pemotongan rapat dan label pembicara

Kandidat mentah terbaik pada 65 rekaman pengembangan Maleo tetap konsensus Nemotron. DER 17,88%, JER 28,73%, jumlah tepat 50/65 dan pembicara singkat 19/29. Semua model dijalankan di GitHub pada satu CPU dan batas 2.300 MiB.

[Uji transfer yang dibekukan sebelum skoring](https://github.com/mirzasnowy/recaps/actions/runs/52829410014) memisahkan 65 klip pengembangan, 45 klip hiburan dan film Indonesia, dan 50 rapat NOTSOFAR1 Eval Inggris dengan anotasi manusia. Rotasi mengubah DER pengembangan 17,88% ke 17,79%, klip Indonesia 22,81% ke 23,72%, dan rapat Inggris 18,28% ke 16,66%. Hitungan tepat Inggris naik 30/50 ke 42/50. Pada Indonesia, pembicara singkat turun 16/36 ke 14/36. Durasi, jenis rekaman dan anotasinya berbeda. Rotasi tidak dipilih sebagai pengganti umum. [Kalibrasi lima lipatan](https://github.com/mirzasnowy/recaps/actions/runs/52831850045) pada 65 klip memberi DER 18,51% dari 17,88%. Pada 30 rapat Inggris tambahan, kalibrasi memberi DER 20,93% dari 18,20% dan jumlah tepat 16/30 dari 23/30. Kalibrasi ditolak. [PR #102](https://github.com/mirzasnowy/recaps/pull/102) mengonfirmasi hasil pada 20 rapat Inggris tambahan. DER 16,95% ke 15,98%, jumlah tepat 11/20 ke 16/20 dan P95 RTF 0,3065 pada satu CPU. Interval 95% perubahan DER -1,75 sampai -0,38 poin. Hasil mencakup rapat Inggris panjang. [Run konfirmasi](https://github.com/mirzasnowy/recaps/actions/runs/52837867722).

Seluruh ICSI tercantum di [data latih Nemotron](https://huggingface.co/nvidia/Nemotron-3-Diarization#training-and-evaluation-datasets). Keluarkan semua 24 calon ICSI dari audit independen. Tes baru beranotasi memberi bukti transfer, dengan sumber pretraining campuran yang tidak seluruhnya dapat diaudit dan tanpa jaminan pemisahan pembicara lintas rapat. Bilingual alami, speaker singkat, dan kualitas aplikasi masih terbuka. PR #98 dan percobaan lanjutan tetap draf.

### Audit Luna 31 Desember 2026

Bukti repo menggunakan [main `0091fbe`](https://github.com/mirzasnowy/recaps/commit/0091fbe0387797a43e0cff470aad8d1e097402fd) dan kandidat `2888193` dengan tree identik. GitHub telah menghapus branch sumber #52. Branch kandidat dipulihkan pada SHA itu untuk menerima PR audit. Main, layanan, data pengguna dan DNS tetap. Checklist resmi tetap 32/51.

- [Sesi pada source rilis](https://github.com/mirzasnowy/recaps/blob/0091fbe0387797a43e0cff470aad8d1e097402fd/apps/api/app/routers/auth.py#L167) dibuat setiap login dengan TTL default 30 hari. [Daftar sesi](https://github.com/mirzasnowy/recaps/blob/0091fbe0387797a43e0cff470aad8d1e097402fd/apps/api/app/routers/auth.py#L309) hanya mengembalikan ID, waktu dan penanda sesi saat ini. Jumlah 13 dan tanggal per sesi berasal dari Luna, **BELUM TERUJI** independen karena akses sesi QA tidak digunakan. [Reset dan perubahan sandi](https://github.com/mirzasnowy/recaps/blob/0091fbe0387797a43e0cff470aad8d1e097402fd/apps/api/app/routers/auth.py#L385) sudah mencabut sesi lama dan token ekstensi. PR [#101](https://github.com/mirzasnowy/recaps/pull/101) memberi label browser dan perangkat tanpa menyimpan IP, mengganti cookie yang sama, membatasi 10 sesi, dan menambahkan pencabutan semua sesi lain dengan konfirmasi. Perubahan sandi dan penerbitan sesi pengganti berlangsung dalam satu transaksi. Migrasi hanya menambah kolom nullable. 28 tes API lokal lulus. Run Chromium [52837612175](https://github.com/mirzasnowy/recaps/actions/runs/52837612175) lulus pada `c042ed6` untuk label, konfirmasi, 401 sesi lain dan 200 sesi aktif. Head sesudah perbaikan urutan kunci akun `c74f244` memiliki run terpisah. Tidak ada pencabutan sesi di live.
- [Validasi konfigurasi rilis](https://github.com/mirzasnowy/recaps/blob/0091fbe0387797a43e0cff470aad8d1e097402fd/apps/api/app/config.py#L64) menerima default signing storage. Nilai runtime produksi **BELUM TERUJI**. Penyimpanan lokal memakai HMAC, sedangkan S3 memakai signing SDK. [PR #100](https://github.com/mirzasnowy/recaps/pull/100) pada `9f776e1` lulus 6/6 CI. API prod sintetis di loopback berhenti pada setting yang kosong dan memberi health 200 saat dikonfigurasi dengan nilai valid. Konfigurasi aktual harus dipastikan sebelum setiap deploy.
- DNS publik kedua nama staging dan status mengembalikan NXDOMAIN dari Google serta kedua nameserver Cloudflare otoritatif. Cek HTTPS berhenti di resolusi nama. Riwayat DNS, sertifikat, dan HTTP kosong yang terlihat oleh Luna belum dapat diperiksa pada window sekarang. Caddy di repo hanya mendefinisikan origin utama lewat RECAPS_DOMAIN. [Runbook staging](https://github.com/mirzasnowy/recaps/blob/0091fbe0387797a43e0cff470aad8d1e097402fd/docs/legacy/runbook.md#L132) mensyaratkan env, DB dan bucket privat terpisah. Env, DB, bucket, scope akses, semua secret dan lintas sesi aktual **BELUM TERUJI**. Tidak ada rute SSH operator aktif saat dicek. [PR #103](https://github.com/mirzasnowy/recaps/pull/103) pada `b6d2abc` menambahkan pemeriksaan Docker baca saja untuk dua proyek Compose pada satu host, dengan status saja dan tiga fixture. Dua proses API loopback dengan database sintetis berbeda memberi 200 untuk sesi sendiri dan 401 untuk sesi dari proses lain. Ini pembuktian lokal, staging aktual belum dapat diperiksa. Operator perlu memberi akses privat yang sudah disetujui atau bukti status tanpa secret sebelum verifikasi runtime.
- GET live memberi health dan readiness 200, opsi billing dan preview false, sesi anonim 401, dan jalur preview, debug, impersonate, metrics, docs serta OpenAPI yang diperiksa 404. [Preview](https://github.com/mirzasnowy/recaps/blob/0091fbe0387797a43e0cff470aad8d1e097402fd/apps/api/local_preview.py#L117) hanya didaftarkan oleh peluncur loopback. Route metrik internal diputus Caddy. Docs OpenAPI internal dan 404 publik adalah dua lapisan berbeda. EXPOSE_DEV_TOKENS ditolak validator dan penerbitan dev token memeriksa is_dev. Saklar server yang ada tetap. Tidak ada probe login pengguna live, token lintas lingkungan live, billing, perubahan DNS, atau deploy.

Konteks pengembangan disimpan di Mem0 lokal. Snapshot CI per SHA harus dibaca dari PR terkait, dengan bukti staging terpisah. Dokumentasi ini tidak menambah centang beta.

#### Catatan eksperimen sebelumnya

[Nemotron pada 65 PCM Maleo yang cocok](https://github.com/mirzasnowy/recaps/actions/runs/52785006740) memperbaiki DER Sortformer 26,96% ke 18,61%, JER 42,19% ke 30,28%, jumlah tepat 38/65 ke 50/65, pembicara singkat 15/29 ke 19/29 dan DER overlap 40,10% ke 32,51%. Pada 28 podcast DER 20,92% dan jumlah tepat 16/28. Pada 17 podcast tambahan DER 23,74% dan jumlah tepat 14/17. Talkshow mencapai DER 9,01% dan jumlah tepat 20/20. Pada sembilan klip lima orang DER 32,36% dan jumlah tepat 2/9. P95 RTF 0,075 dan puncak RSS proses 930,3 MiB, dengan satu CPU dan batas 2.300 MiB tanpa OOM. Puncak cgroup lebih rendah karena cache bobot dapat dibagi dengan host, sehingga laporan mempertahankan kedua metrik memori.

Seluruh 15 kesalahan jumlah berupa kekurangan label. Ucapan terlewat menyumbang 10,09 poin DER, ucapan palsu 5,30 dan salah identitas 3,22. [PR #98 pada `51ecdf3`](https://github.com/mirzasnowy/recaps/blob/51ecdf37e19fc258b0d34e2bdbf356869add89e8/eval/asr/speaker-development-evidence.md) menilai ambang probabilitas 0,40 dan 0,45 terhadap 0,50 dari keluaran satu inferensi yang sama. Ini tetap eksperimen pengembangan bahasa Indonesia. Audit multibahasa independen, kualitas pembicara singkat, kata dan jalur aplikasi masih terbuka.

[Kalibrasi penghubung](https://github.com/mirzasnowy/recaps/actions/runs/52782435480) mencapai DER 28,64% dan jumlah tepat 19/65. [Diagnostik embedding](https://github.com/mirzasnowy/recaps/actions/runs/52779957329) mengikat 269 fragmen ke RTTM manusia hanya untuk penilaian. Pada ambang 0,60, 92,2% dari 179 pasangan seidentitas tersambung dan nol dari 343 pasangan berbeda lolos. Bukti ini tidak mencakup semua fragmen pendek. Bobot Nemotron resmi dipin dan baru berjalan dalam lab GitHub. Belum ada integrasi atau deploy fitur dari batch ini.

[Bukti PR #98 pada `ddfee2f`](https://github.com/mirzasnowy/recaps/blob/ddfee2f4f92dab33605b6333651186d585f9d2d1/eval/asr/speaker-development-evidence.md) memuat diagnostik, perbandingan model, dan kontrol transkrip. Pada sembilan klip dengan lima pembicara, Sortformer memberi jumlah tepat 0/9. Untuk orang yang bicara paling singkat, Sortformer mendeteksi 98,5% durasi bicaranya saat sendirian, dengan 29,9% label benar. Penghubung global memberi 55,6% label benar pada bagian itu, tetapi hitungan keseluruhan memburuk ke 17/65 dan DER naik ke 29,11%. Eksperimen kemunculan suara tambahan tidak mengubah hasil pada 65 klip. [Diagnostik](https://github.com/mirzasnowy/recaps/actions/runs/52768643377).

Polyvoice Balanced VBx memperoleh DER 65,67%, hitungan tepat 5/65 dan label berlebih di 60/65. Puncak 510,4 MiB, P95 RTF 0,038, tanpa OOM pada satu CPU. Pembanding AHC mencapai DER 53,17%, hitungan 2/65, P95 RTF 0,129 dan puncak 537,6 MiB. Kedua hasil lebih lemah dari Sortformer. Eksperimen berikutnya mengizinkan gabung fragmen yang tidak bersamaan dengan dukungan seluruh embedding minimal 0,75. dscore membandingkan delapan fixture DER interval dan JER grid dengan selisih di bawah 0,000001 poin. [Run VBx](https://github.com/mirzasnowy/recaps/actions/runs/52774662374). [Run AHC](https://github.com/mirzasnowy/recaps/actions/runs/52776157031). [Run scorer](https://github.com/mirzasnowy/recaps/actions/runs/52768643510).

Pada dua rapat sekitar 30 menit, fitur mel per blok mempertahankan hash fitur dan segmen lengkap. EN2002c turun 2.098,2 ke 1.243,8 MiB dan TS3003c turun 2.137,5 ke 1.269,4 MiB tanpa OOM. Berkas ini masih mencatat hasil CI, dan opsi aplikasi tetap mati. Dua belas klip AMI membuktikan 682/1.041 kata non-overlap memperoleh label tepat setelah pemulihan serta hanya 17/104 kata overlap. Audio natural bilingual beracuan manusia dan audit holdout belum tersedia. [Rapat panjang](https://github.com/mirzasnowy/recaps/actions/runs/52746232380). [Audit kata](https://github.com/mirzasnowy/recaps/actions/runs/52747292317).

[Diarization 65 klip publik Maleo](https://github.com/mirzasnowy/recaps/blob/2c377a5a18f98f40ea055dd83f796d24543ef43b/eval/asr/speaker-development-evidence.md#skrining-bilingual-pada-podcast-maleo) mencakup 45 podcast dan 20 talkshow dengan RTTM manusia. Sortformer mengurangi DER dari 33,96% ke 26,96% dan meningkatkan hitungan tepat dari 22/65 ke 38/65. Pada talkshow, DER 24,44% ke 14,17% dan jumlah tepat 8/20 ke 18/20. Penghubung 10 detik memberi DER 16,14% dan jumlah tepat 6/20. [Run talkshow](https://github.com/mirzasnowy/recaps/actions/runs/52740031313).

Pemilik memilih melanjutkan dengan Maleo publik. [Podcast](https://github.com/mirzasnowy/recaps/actions/runs/52737393604) dan [talkshow](https://github.com/mirzasnowy/recaps/actions/runs/52739860572) mencakup 655 potongan skrining bahasa. POD_018 jadi kandidat Inggris dan Indonesia dari dua model, tetapi label Inggris masih lemah. POD_005 berbeda hasil antarmodel. TSH_020 masuk kandidat lemah dari satu model. Tidak ada klip yang dihitung sebagai acuan bilingual manusia. [Daftar enam kandidat dan timestamp](https://github.com/mirzasnowy/recaps/blob/2c377a5a18f98f40ea055dd83f796d24543ef43b/eval/asr/speaker-maleo-language-candidates.json). Hari Minggoean tetap tercatat sebagai calon sumber uji ASR bila akses tersedia.

[Dua pasangan rapat pada runner yang sama](https://github.com/mirzasnowy/recaps/actions/runs/52727227591) membuktikan ekstraksi fitur per blok menurunkan puncak RAM 2.297,5 ke 1.284,0 MiB dan 2.137,5 ke 1.271,4 MiB. Checksum segmen identik pada kedua pasangan dan seluruh job tanpa OOM. Opsi worker `ASR_BLOCKED_FEATURES` bawaan mati pada draf #98. Pengujian melalui konfigurasi asli berjalan. [DiariZen](https://github.com/mirzasnowy/recaps/actions/runs/52725971421) mencapai DER 36,52% dan RTF 3,157 pada enam klip, sehingga melampaui batas waktu.

Pemilik memilih [Maleo Short 1.5H](https://huggingface.co/datasets/maleo-ai/maleo-short-1.5H) untuk diarization dan [Hari Minggoean](https://datacollective.mozillafoundation.org/datasets/cmhlvswz200fio007c7szypw8) sebagai calon sumber ASR bilingual. [Pemindaian 45 podcast Maleo](https://github.com/mirzasnowy/recaps/actions/runs/52737393604) menghasilkan petunjuk bahasa untuk peninjauan, dengan identitas pembicara dari RTTM manusia. Hari Minggoean adalah monolog campur Indonesia, Inggris dan Jawa, transkrip ditinjau manusia, tanpa kolom pembicara dan unduhan membutuhkan akses. Tidak ada unduhan dataset tersebut pada batch ini. [Gerbang rilis](https://github.com/mirzasnowy/recaps/blob/d4a0cf6b582b59c992dff4cb723af253097ebb26/eval/asr/speaker-release-gate.md).

[Validasi 17 klip Indonesia lain](https://github.com/mirzasnowy/recaps/actions/runs/52720775474) menurunkan DER dari 38,92% pada Sherpa ke 35,08% pada Sortformer dan menaikkan jumlah tepat dari 7/17 ke 12/17. Aturan gabungan mencapai DER 36,02% dan jumlah 10/17. [WeSpeaker 0,66](https://github.com/mirzasnowy/recaps/actions/runs/52722225455) pada PCM yang sama mencapai DER 37,25% dan jumlah 10/17. Ambang dan model bawaan tetap. Pada [12 cuplikan Inggris](https://github.com/mirzasnowy/recaps/actions/runs/52719825392), pemulihan ucapan mencocokkan 707 dari 1.041 kata non-overlap. Label benar pada 682 dari 697 kata cocok yang punya label. tcpWER 41,33%.

[Intake ICSI](https://github.com/mirzasnowy/recaps/actions/runs/52722769473) mencatat 24 dari 30 jendela 15 menit lolos pemeriksaan awal durasi audio dan kesesuaian label RTTM serta STM. Semua memiliki overlap setidaknya satu detik. Fingerprint audio, peninjauan manusia terpisah dan uji model belum disahkan. [Uji lima menit dengan dua seed](https://github.com/mirzasnowy/recaps/actions/runs/52720775457) mengurangi RAM sekitar 639–910 MiB pada TS3003c dengan efek akurasi yang berbeda antarulangan. Draf #98 pada `199a2eb` menjalankan pembanding DiariZen, pemisahan proses, pemulihan singkat dan fingerprint ICSI. [Gerbang rilis pembicara](https://github.com/mirzasnowy/recaps/blob/199a2ebe8070b348e0069b26ff3f75318108d66a/eval/asr/speaker-release-gate.md).

[Dua rapat 30 menit di lokasi berbeda](https://github.com/mirzasnowy/recaps/actions/runs/52715771229) memakai SHA audio dan posisi sambungan yang sama per pasangan. Pada EN2002c, puncak RAM 2.297,2 ke 1.298,1 MiB, RTF 0,303 ke 0,621, jarak edit 2.920 ke 2.437 dari 6.982 kata dan kesalahan dekat sambungan 94 ke 71. Pada TS3003c, puncak RAM 1.918,0 ke 1.226,3 MiB, RTF 0,458 ke 0,461, jarak edit 1.004 ke 1.067 dari 3.761 kata dan kesalahan dekat sambungan 51 ke 53. Keempat job selesai tanpa OOM pada satu CPU dan 2.300 MiB. Pemburukan di TS3003c menahan opsi empat menit. Probe berikutnya menguji konteks antarpotongan.

[Perbandingan Sortformer pada 28 rekaman Indonesia](https://github.com/mirzasnowy/recaps/actions/runs/52717283639) mengurangi DER dari 36,32% ke 29,26% dan JER dari 62,13% ke 49,17% dibanding Sherpa mentah. Hitungan tepat 7/28 ke 8/28. Sortformer tepat 8/21 pada rapat hingga empat pembicara dan 0/7 pada rapat lima pembicara. Puncak proses 1.294 MiB. Penghubung label menyeluruh sedang diuji pada `795f5f0`, dengan studi embedding dan konteks masih berjalan.

Pada EN2002c, eksperimen empat menit menurunkan puncak kontainer dari 2.297 ke 1.429 MiB pada satu CPU dengan batas 2.300 MiB, tanpa OOM. Proses naik dari 550 ke 631 detik. Pada 6.982 kata acuan, kesalahan jarak edit per interval tetap 30 detik turun dari 2.920 ke 2.447. Skor ini memakai posisi segmen ASR sebagai perkiraan posisi kata. [Run berpasangan](https://github.com/mirzasnowy/recaps/actions/runs/52688338000).

Penggabungan jendela bilingual sudah dikeluarkan dari aplikasi. Pada tiga sampel rakitan, DER setelah ASR naik dari 42,57% ke 46,06% walau rasio waktu turun dari 1,922 ke 1,491. Pada 28 rekaman Indonesia dengan RTTM manusia, dua ambang koreksi label tidak memindahkan label. DER 36,40%, JER per pembicara 62,34%, dan hitungan tepat 7/28. Sebanyak 16 rekaman tambahan memiliki DER 38,82% dan hitungan tepat 2/16. [Uji jendela bilingual](https://github.com/mirzasnowy/recaps/actions/runs/52689409967) dan [uji Indonesia](https://github.com/mirzasnowy/recaps/actions/runs/52716319139).

[Draf #98](https://github.com/mirzasnowy/recaps/pull/98) berada di `2fe8aa1` saat catatan ini dibuat. [Protokol rilis](https://github.com/mirzasnowy/recaps/blob/2fe8aa1788be78804acf2c6ccd8dc67a836a5305/eval/asr/speaker-release-gate.md) mensyaratkan uji akhir manusia terpisah untuk Indonesia, Inggris dan bilingual alami. [Probe dua rekaman panjang](https://github.com/mirzasnowy/recaps/actions/runs/52715771229) membandingkan kesalahan di sambungan dan model lama pada audio identik. [Sortformer 28 rekaman Indonesia](https://github.com/mirzasnowy/recaps/actions/runs/52717283639) dan studi WeSpeaker, CAM++ serta ERes2Net memakai set pengembangan. Periksa kesalahan label, jumlah orang, waktu, dan kasus yang memburuk sebelum memilih konfigurasi.

Checklist tetap 32/51. Inferensi dilakukan di GitHub Actions dengan audio publik. Tidak ada aktivasi diarization, merge, perubahan staging, atau PAYG pada batch ini. Kekurangan bukti saat ini mencakup uji akhir bilingual alami, jumlah pembicara, dan P95 memori serta waktu.

### Hasil lanjutan kualitas dan memori pembicara

[Laporan pengembangan](https://github.com/mirzasnowy/recaps/blob/783459560d29b28b898a73524cbb0bba315c9bc5/eval/asr/speaker-development-evidence.md) mencakup uji 50 kasus, 12 cuplikan lewat jalur unggah dan 9 rekaman Indonesia penuh. [Sortformer](https://github.com/mirzasnowy/recaps/actions/runs/52681522566) menurunkan DER 25,83% ke 16,59% dan JER 55,69% ke 38,77%. Jumlah tepat turun 5/9 ke 4/9. Puncak proses gabungan sekitar 1.134 MiB. Cache streaming eksperimental dan model hanya memiliki empat kanal keluaran. Belum ada konfigurasi yang memenuhi target jumlah pembicara.

[Opsi pemulihan ucapan](https://github.com/mirzasnowy/recaps/actions/runs/52681522750) diuji melalui fungsi unggah pada 1.176 kata Inggris. WER 47,11% ke 45,58% dan DER interval setelah Whisper 40,31% ke 39,40%. Kasus yang memburuk nol, kata tambahan tetap 77, dan jumlah tepat 1/12. Waktu proses naik dari 0,437 ke 0,597 kali durasi audio. Uji model dan kosakata asli dilakukan di runner publik tanpa data pengguna. Mode uji ini bawaan mati dan belum punya bukti pemulihan bilingual.

[Uji sumber daya](https://github.com/mirzasnowy/recaps/actions/runs/52681522579) menyelesaikan 30 menit dalam 535 detik pada 1 CPU. Peak cgroup 2.294,73 MiB dari batas 2.300 MiB. Sisa 5,27 MiB terlalu sempit untuk aktivasi. Audit lanjutan memisahkan tahap Whisper dan tahap diarization, serta membandingkan pelepasan model Whisper sebelum proses pembicara. Bandingkan checksum segmen dan puncak cgroup. Run pada `d57dde9` menguji ini. Sortformer juga diuji pada kelompok Inggris, Indonesia dan bilingual rakitan, dengan kasus di atas kapasitas dicatat.

Target produksi dan uji buta manusia tetap terbuka. Checklist 32/51 tidak berubah. [PR #98](https://github.com/mirzasnowy/recaps/pull/98) tetap draf dan eksperimen tidak diaktifkan. Staging dan tag rilis sebelumnya tidak berubah.

### Audit pembicara 50 kasus

[Run berpasangan](https://github.com/mirzasnowy/recaps/actions/runs/52628063983) membandingkan `2dcc833` dengan `8d11aa0` pada PCM yang sama untuk setiap pasangan. Audit memuat 16 cuplikan rapat Inggris, 16 percakapan Indonesia dengan perkiraan kanal, 10 rakitan bilingual manusia dan 8 sintetis. Delapan checksum sintetis berbeda dari run terdahulu, jadi gunakan tabel perbandingan dari satu run. Jumlah speaker berlebih turun dari 28 ke 3 kasus. Ucapan dari pembicara yang jarang muncul masih sering terlewat. DER sintetis meningkat dari 21,46% ke 29,87%. DER jalur Whisper berpasangan 54,78% ke 55,04%.

[Kriteria produksi](https://github.com/mirzasnowy/recaps/blob/5f6ed1b11915af645e1e2f2eeb6689e45541d58d/eval/asr/speaker-release-gate.md) menetapkan data akhir yang terpisah, batas DER, JER, ketepatan jumlah, kata dan speaker, resource serta integrasi. Audit 50 kasus menjadi data pengembangan. Pengukuran baru menguji perbaikan timestamp dan ambang clustering pada [run kalibrasi](https://github.com/mirzasnowy/recaps/actions/runs/52674453186). Eksperimen WeSpeaker dan CAM++ memakai RTTM manusia dari [Maleo](https://github.com/mirzasnowy/recaps/actions/runs/52674975761). Periksa hasil kedua run sebelum memilih model. Belum ada hasil yang meluluskan gerbang produksi. Perubahan hanya pada [draf #98](https://github.com/mirzasnowy/recaps/pull/98). Staging, main dan hitungan checklist tetap seperti rilis sebelumnya.

### Rilis Git dan evaluasi pembicara

Pemilik menyetujui merge [PR #52](https://github.com/mirzasnowy/recaps/pull/52) dan tag. Persetujuan ini menggantikan penundaan merge sebelumnya. Belum ada bukti retest baru Luna untuk Base, panas perangkat, kunci browser, ringkasan dan tanya jawab Groq nyata.

Staging tetap memakai `2888193f1f731c5e58ec79bab4ae7570b4efa028` dengan 9 pemeriksaan lulus sebelum merge. Hasil squash di main [`0091fbe0387797a43e0cff470aad8d1e097402fd`](https://github.com/mirzasnowy/recaps/commit/0091fbe0387797a43e0cff470aad8d1e097402fd) dan kandidat memiliki tree Git identik `78ecc9ff95487fdff95dc997d49e3f51bef659fb`. Kedua [pemeriksaan](https://github.com/mirzasnowy/recaps/actions/runs/52577244278) [main](https://github.com/mirzasnowy/recaps/actions/runs/52577244276) selesai sukses. Tag beranotasi [`release-0091fbe`](https://github.com/mirzasnowy/recaps/tree/release-0091fbe) diverifikasi langsung di remote. Peninjauan otomatis menolak dorongan tag `v0.1.0-beta.1` karena alur publikasi image dan GitHub Release. Tag berbasis SHA tidak memicu publikasi tersebut. Tidak ada deploy, undangan atau perubahan billing dari rilis Git ini. Branch sumber di GitHub terhapus otomatis. Worktree kandidat dipertahankan.

[PR #98](https://github.com/mirzasnowy/recaps/pull/98) pada `2dcc83380c598b303d9a618c3c23abf6301b4546` adalah draf terpisah berbasis main. [CI](https://github.com/mirzasnowy/recaps/pull/98/checks) 9 dari 9 dan 29 tes API lokal lulus. [PR #64](https://github.com/mirzasnowy/recaps/pull/64) tetap terpisah dengan target otomatis main. Jangan gabungkan dua implementasi yang tumpang tindih. Label per rapat dan penggantian nama hanya untuk unggahan Faster Whisper yang dikonfigurasi. Model tidak diaktifkan di staging, live atau Mode Privat.

[Laporan dan perintah reproduksi](https://github.com/mirzasnowy/recaps/blob/2dcc83380c598b303d9a618c3c23abf6301b4546/eval/asr/speakers.md) mencakup 13 kasus, 2731,86 detik di lab terisolasi satu CPU dan memori 2300 MiB. Akses sementara dipulihkan. Jumlah pembicara tepat meningkat dari 4 ke 12 kasus. DER gabungan turun dari 25,34% ke 20,66%, sementara ucapan yang terlewat naik dari 9,97% ke 10,68%. Enam sampel sintetis Indonesia, Inggris dan campuran memakai tiga atau empat varian berbeda dengan acuan waktu. AMI menyediakan anotasi rapat manusia. Acuan dialog Indonesia dihitung dari kanal. Kasus bilingual manusia dibuat dari klip terpisah. Data digunakan dalam pengembangan dan sebagian dipakai ulang.

Kasus lima suara masih menghasilkan enam label. Setelah Whisper, dialog Indonesia memiliki label pada 29 dari 36 segmen dan DER 77,30% terhadap perkiraan kanal. Satu sampel campuran sintetis seluruhnya ditandai Inggris. Prioritaskan cakupan waktu ASR, suara singkat dan tumpang tindih. Uji buta rapat manusia bilingual alami dengan anotasi independen sebelum aktivasi. Checklist tetap 32 dari 51 dan gerbang ekspansi pilot tetap berlaku.

### Kunci AI dan pemuatan Base di Mode Privat

Staging memakai `2888193f1f731c5e58ec79bab4ae7570b4efa028` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `2888193f1f731c5e58ec79bab4ae7570b4efa028`. Lihat [hasil retest dan bukti terbaru](#kunci-ai-dan-pemuatan-base-di-mode-privat). Pemulihan kunci dan pemuatan Base menunggu uji iPhone. Tiny tetap bawaan. Penundaan merge pada saat pengujian ini sudah digantikan persetujuan pemilik di atas.

Laporan 29 Des 2026 pada `32bd20c` mencakup kegagalan memuat Base serta kegagalan ringkasan dengan nama model di layar dan kunci tidak tersedia di browser. Nama model dan akhiran kunci berasal dari profil akun. Ketersediaan salinan terenkripsi di iPhone saat kejadian tidak diketahui.

[PR #96](https://github.com/mirzasnowy/recaps/pull/96) masuk di `8885e64`. [CI](https://github.com/mirzasnowy/recaps/actions/runs/52539025129/job/162560329120) lulus 6 dari 6 setelah mengulang satu timeout tes demo halaman depan. Di browser kedua dengan sesi sama tanpa kunci lokal, Privat mengarahkan ke Atur AI tanpa mengirim transkrip. Browser dengan kunci yang dapat dibuka berhasil meringkas dan menjawab melalui API uji dan penyedia simulasi. Saat profil mengharuskan kunci browser, aplikasi mencocokkan penyedia dan akhiran kunci sebelum menawarkan koneksi. Jika kunci di browser hilang, simpan ulang sekali di browser yang sama. Jangan meminta atau mencatat kunci.

[PR #97](https://github.com/mirzasnowy/recaps/pull/97) lulus [6 dari 6](https://github.com/mirzasnowy/recaps/actions/runs/52541845669/job/162561407041). Perubahan graf seluler memakai buffer asli. Kedua hash tetap diperiksa. Worker v13 menerima kepemilikan buffer tanpa menyalin Blob besar. Uji Chromium layar sentuh mengunduh bobot Base asli dan memproses MP3 sintetis lokal mono 24 kHz saat offline. Tes memeriksa isi transkrip, pilihan Base dan nol POST. Pengukuran akurasi pada bagian berikut berasal dari kandidat sebelumnya.

[CI kandidat](https://github.com/mirzasnowy/recaps/actions/runs/52545149500/job/162572813728) lulus 9 dari 9. SSH terputus saat aktivasi. Tanpa mengulang aktivasi, pembacaan ulang E5 mengonfirmasi marker, image empat layanan, skema 0012 dan readiness. Aturan akses sementara dipulihkan persis. Permintaan awal runtime mencapai batas waktu. Pengulangan HTTPS berhasil memverifikasi worker, runtime, decoder dan aset halaman Privat. #52 masih draft. #64 tetap terpisah. Status 32 dari 51 tetap.

Belum teruji di iPhone pengguna dengan kunci dan MP3 aslinya. Akses workflow tidak tersedia untuk menambah WebKit ke CI. RAM laptop terlalu rendah untuk uji ulang berat. Penyebab spesifik kegagalan Base, suhu dan puncak memori iPhone belum terukur. Luna perlu menguji Base pada rekaman lama dan baru, dua bahasa, nama, dua keputusan bersitasi, reload, status lintas browser, Tes koneksi, ringkasan Groq nyata dan alur penuh sebelum persetujuan.

### Akurasi Whisper Base di Mode Privat

Staging memakai `32bd20ca460a0bf3ef926e15cde1a384a78c7659` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `32bd20ca460a0bf3ef926e15cde1a384a78c7659`. Lihat [hasil retest dan bukti terbaru](#akurasi-whisper-base-di-mode-privat). Whisper Base tersedia sebagai pilihan lokal. Tiny tetap bawaan. Akurasi umum dan beban di HP masih perlu diuji. Rilis dan tag menunggu retest Luna.

Pada 29 Des 2026, [PR #95](https://github.com/mirzasnowy/recaps/pull/95) dari `d61fca9` lulus [6 dari 6](https://github.com/mirzasnowy/recaps/actions/runs/52524434223) dan masuk ke kandidat. [CI #52](https://github.com/mirzasnowy/recaps/actions/runs/52525804890/job/162506504604) lulus 9 dari 9. #52 tetap draft. #64 tetap terpisah. Setelah koneksi SSH terputus saat aktivasi, pembacaan ulang membuktikan marker, image empat layanan, skema 0012 dan readiness sesuai kandidat. Aturan SSH sementara sudah dipulihkan. HTTPS publik memverifikasi pilihan Base di bundel halaman Privat, revisi bobot, worker v12, decoder MP3 dan runtime CPU. Billing mati.

Pilih Model transkripsi lalu Base di Mode Privat. Unduhan pertama sekitar 93 MB. Audio diproses lokal. Tiny tetap pilihan ringan. Model dipisah di cache dan disimpan bersama posisi proses. Transkripsi ulang catatan berisi segmen membuat salinan agar hasil sebelumnya tidak tercampur. Base mempertahankan konteks sepanjang jeda pendek dan memakai petunjuk umum bahasa Inggris yang dibuang dari keluaran. Tidak ada penggantian kata khusus rekaman.

Uji lokal Chromium sentuh memakai mesin nyata dengan model tersimpan dan satu utas. Pada MP3 pengembangan 36,6 detik dengan acuan manual, Tiny menghasilkan 11 edit dari 69 kata. Base menghasilkan 0 dari 69 pada Otomatis dan Campuran, tujuh segmen, dua bahasa dan dua kutipan keputusan. Hasil ini dipakai saat pengembangan. Pada Otomatis, durasi Base 49 detik, waktu CPU teramati 13,4 detik dan puncak jumlah working set proses uji 1095 MiB. Pengukuran Tiny sebelumnya 23 detik, CPU 7 detik dan 722 MiB. Angka dari laptop tidak mengukur suhu atau batas memori iPhone.

| Data | Jumlah | Tiny otomatis | Base otomatis |
| --- | ---: | ---: | ---: |
| FLEURS tambahan dengan ID kalimat terpisah, 7 Indonesia dan 7 Inggris | 14 | 177/289 (61,25%) | 109/289 (37,72%) |
| FLEURS untuk perbandingan pemotongan audio | 15 | 170/277 (61,37%) | 79/277 (28,52%) |
| Gabungan bilingual dari rekaman yang sama | 7 | 165/249 (66,27%) | 73/249 (29,32%) |
| Rapat sintetis eSpeak NG di luar empat contoh pengembangan | 12 | 198/221 (89,59%) | 143/221 (64,71%) |

WER dihitung dari jumlah edit dibagi kata acuan. Huruf kecil, tanda baca dipisah, angka dan ejaan kata tidak disetarakan. Data gabungan memakai ulang audio sehingga tidak boleh dijumlahkan sebagai rekaman independen. Mode Campuran Base pada tujuh gabungan mencapai 69/249 (27,71%). Uji tambahan 14 rekaman memberi 80/141 kesalahan Indonesia dan 29/148 Inggris pada Base otomatis. Tuturan Indonesia, angka dan ucapan sintetis masih sering salah. Naskah TTS adalah acuan masukan. Pelafalan hasil sintesis belum dinilai penutur independen. Lihat paket lokal di `.taste-skill/luna-muse-audio/rapat-uji-16.zip` dan skor per klip. Rekaman pribadi tetap di luar Git.

Uji instalasi tambahan pada browser lokal tertahan pengaman RAM. Belum ada bukti menyeluruh pengunduhan Base langsung dari penyedia di HP. Luna perlu menguji unduh dan ganti model, Otomatis dan Campuran, suhu, batal dan lanjut, buka ulang, salinan dan edit lama, akurasi keputusan dan nama, dua sitasi, katalog Groq tersimpan serta alur penuh. Tahan promosi dan tag sampai Luna menyatakan lulus.

### Beban Whisper di HP

Staging memakai `6d8266f47f77c4a6e6a03077cb41652c658ebd9e` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `6d8266f47f77c4a6e6a03077cb41652c658ebd9e`. Lihat [hasil retest dan bukti terbaru](#beban-whisper-di-hp). Transkripsi Privat selesai di HP pengguna. Akurasi keputusan dan nama masih bermasalah. Rilis dan tag menunggu retest Luna.

Pada 29 Des 2026, retest 18e69b1 di HP belum lulus. Mode Privat dengan Deteksi otomatis menghasilkan satu segmen sementara indikator tetap 0%. Pengguna melaporkan panas, error dan reload. Bukti ini menggantikan hasil simulasi sebelumnya untuk keputusan rilis. Penyebab reload pada HP belum dipastikan.

[PR #94](https://github.com/mirzasnowy/recaps/pull/94) memakai satu worker per proses, mesin CPU yang lebih kecil, satu utas, serta jeda antarbagian. HP memakai konteks encoder 15 detik untuk potongan audio hingga 10 detik dan proyeksi integer. Model asli tetap di cache. Aplikasi memeriksa SHA-256 sebelum dan setelah konversi lokal. Antarmuka menampilkan tahap aktif dan memperbarui persentase setelah penyimpanan. Instalasi lama perlu memilih Perbarui Whisper sekali saat online. Tidak diperlukan kunci LLM.

Uji lokal Chromium pada file yang sama dengan Deteksi otomatis membandingkan 18e69b1 dan perbaikan. Pemuatan worker turun dari tujuh menjadi satu, durasi pemrosesan dari 58 ke 23 detik, waktu CPU proses browser yang teramati dari 28 ke 7 detik dan puncak jumlah working set dari 888 ke 722 MiB. Sampel satu kali per versi. Chromium mode Campuran juga selesai dalam 23 detik. WebKit Windows dengan dua inti diizinkan selesai dalam 39 detik pada Deteksi otomatis. Hasil ketiganya mencapai 36,60 detik dengan delapan segmen, kedua bahasa, dua keputusan dan tanpa waktu tumpang tindih. Redaksi hasil pengenalan bisa berubah. Belum ada pengukuran suhu atau bukti perangkat iOS fisik.

[CI kandidat 6d8266f](https://github.com/mirzasnowy/recaps/actions/runs/52496460550/job/162407272557) lulus 9 dari 9. PR #94 lulus 6 dari 6 sebelum squash. CI browser menguji pembaruan mesin tanpa mengunduh ulang bobot, Whisper offline, pembatalan, penyimpanan dan reload. Tes preview WAV dan WebSocket terpisah dilewati karena tidak ada fixture pada langkah itu.

Koneksi SSH terputus setelah aktivasi. Pembacaan ulang E5 membuktikan marker SHA, keempat image aktif, skema 0012 dan readiness sesuai. Aturan akses sementara dipulihkan. HTTPS publik memverifikasi worker v11, decoder MP3 dan runtime CPU 11.133.407 byte. Registrasi tersisa 18 dari 20 kursi, billing mati.

Uji antarmuka HTTPS pada Chromium sentuh 390 Ã— 844 memakai MP3 yang sama, bobot model dari salinan lokal, service worker dimatikan dan permintaan tulis jaringan diblokir. Deteksi otomatis memakai simulasi cache bobot lama. Tombol Perbarui Whisper muncul. Tidak ada permintaan ulang bobot. Indikator pertama 9%, satu worker, proses selesai tanpa reload spontan. Pada instalasi baru mode Campuran, uji pertama melewati batas waktu menunggu tombol batal setelah reload. Uji ulang memakai cache aset statis dan memeriksa status proses secara langsung. Setelah permintaan reload pada segmen pertama, proses berlanjut dan selesai. Kedua uji Chromium menyimpan akhir audio 36.600 ms dan delapan segmen, empat Indonesia dan empat Inggris setelah dibuka ulang. Q&A lokal menemukan dua kutipan keputusan sekitar 0:06 dan 0:14. Tidak ada permintaan tulis. Audio dan isi rapat tidak dipublikasikan.

Uji antarmuka penuh WebKit Windows belum selesai. Kasus terisolasi yang tidak memuat aplikasi menunjukkan profil sementara menolak Blob dan File di IndexedDB, sedangkan profil dengan direktori persisten tidak menyimpan entri Cache Storage. Mesin Whisper diuji langsung di WebKit Windows dengan file yang sama. Hasil tersebut tidak membuktikan perilaku iPhone atau penyebab reload.

Retest pengguna setelah PR #94 menghasilkan delapan segmen sampai penutup. Pengguna melaporkan proses cepat dan HP tidak terasa panas. Suhu tidak diukur. Teks dari HP dibandingkan dengan acuan manual dari rekaman yang sama. Ada 11 edit untuk 69 kata acuan (WER 15,9%). Huruf disamakan ke huruf kecil, kata dipisah pada karakter di luar a sampai z dan label serta waktu diabaikan. Hasil satu klip ini tidak mewakili akurasi umum. Kesalahan mengubah makna keputusan dan nama penanggung jawab. Kekeliruan istilah keputusan juga muncul di hasil lokal 18e69b1, sedangkan nama tersebut sebelumnya benar. Perbedaan perangkat dan pengaturan membatasi perbandingan.

Ukur perbaikan akurasi pada beberapa rekaman sambil menjaga beban CPU dan pemrosesan lokal. Luna masih perlu memeriksa Deteksi otomatis dan Campuran di browser HP, kesesuaian dua keputusan dengan audio, nama, pembukaan ulang catatan dan katalog Groq tanpa menempel ulang kunci. #52 tetap draft, #64 terpisah. Tunggu Luna sebelum promosi dan tag.


### Pemulihan transkripsi Privat di HP

Staging memakai `18e69b13f93ab496b79fb560b82b526357bba827` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `18e69b13f93ab496b79fb560b82b526357bba827`. Lihat [hasil retest dan bukti terbaru](#pemulihan-transkripsi-privat-di-hp). Rilis dan tag menunggu retest Luna.

Pada 29 Des 2026, setelah rilis staging 3a48dd1, pengguna melaporkan halaman termuat ulang di tengah transkripsi di Muse dan browser HP lain. Satu segmen awal tersimpan. Belum ada diagnostik perangkat yang memastikan penyebab reload.

- [PR #92](https://github.com/mirzasnowy/recaps/pull/92) menyimpan posisi tiap potongan. Pada layar kecil atau perangkat sentuh, aplikasi menghentikan worker sebelum memulai potongan berikutnya. Tab yang sama mencoba melanjutkan sekali setelah dimuat ulang. Setelah gangguan berikutnya, gunakan tombol lanjut. Pembaruan PWA tidak memuat ulang Mode Privat secara otomatis. Jika Whisper belum tersedia, unduh model dari dekat audio. Transkripsi lokal tidak memerlukan kunci LLM.
- [PR #93](https://github.com/mirzasnowy/recaps/pull/93) menempatkan audio dan kontrol transkripsi di atas formulir file baru pada HP. Beranda dan Privat memakai teks singkat. Label yang tidak dikenali pada mode otomatis ditandai belum pasti.

Uji lokal Chromium sentuh memakai MP3 yang diberikan pengguna. Setelah diputus pada 3,41 detik, proses berlanjut hingga 36,60 detik. Mode Campuran memberi delapan segmen berlabel Indonesia atau Inggris dan dua kutipan keputusan. Deteksi otomatis memberi delapan segmen dengan satu bahasa belum pasti. Kesalahan pengenalan kata masih mungkin. File dan isi rapat tidak masuk Git atau Mem0.

Satu perbandingan terpisah tanpa interupsi pada Chromium laptop menghasilkan delapan segmen yang sama. Jumlah working set seluruh proses browser pada puncak sampel sekitar 911 MiB pada 3a48dd1 dan 900 MiB pada versi baru. Durasi proses masing-masing 44 dan 60 detik. Pengukuran berselang 400 ms ini tidak memastikan perbedaan signifikan atau penggunaan memori iPhone. Pergantian worker menambah waktu proses.

[CI kandidat 18e69b1](https://github.com/mirzasnowy/recaps/actions/runs/52457388211/job/162277802244) lulus 9 dari 9. Kedua PR kecil lulus masing-masing 6 dari 6 sebelum squash ke kandidat. CI browser memakai audio sintetis dan memaksa reload di jalur MP3. Aktivasi pertama terkendala koneksi. Pemeriksaan E5 menemukan 3a48dd1 tetap sehat. Aktivasi berikutnya memverifikasi image 18e69b1, skema 0012, heartbeat worker, readiness privat dan publik serta autentikasi SMTP. Aturan SSH sementara dipulihkan. HTTPS publik memverifikasi worker v10 dan decoder MP3 sesuai sumber, sisa 18 dari 20 kursi, billing mati.

Uji antarmuka staging memakai Chromium sentuh 390 Ã— 844, aset aplikasi dari HTTPS E5, model dari salinan lokal, service worker dinonaktifkan untuk isolasi jaringan. Tombol unduh model tampil sebelum transkripsi dan tidak ada luapan horizontal. Reload dipaksa setelah segmen pertama. Aplikasi melanjutkan otomatis di tab sama. Setelah reload kedua, sesi dan bahasa Campuran tetap sama, status selesai, posisi akhir serta akhir segmen terakhir 36.600 ms. Tersimpan empat segmen Indonesia dan empat Inggris dengan waktu mulai 0:00, 0:03, 0:06, 0:14, 0:21, 0:24, 0:29, 0:34. Q&A lokal menemukan dua keputusan. Tidak ada permintaan tulis jaringan. Uji ini tidak mencakup penghentian proses oleh OS, pembaruan PWA nyata, atau Groq asli.

Retest Luna masih wajib di iPhone dan browser HP yang bermasalah. Gunakan file sama dalam mode Campuran. Pastikan selesai tanpa reload spontan, buka ulang sesi, cek bahasa dan waktu, tanyakan dua keputusan. Pastikan katalog Groq dari koneksi tersimpan muncul tanpa menempel ulang kunci. Tahan #52, main dan tag. #64 terpisah.


### Retest iPhone 22aff6b dan perbaikan

Staging memakai `3a48dd1f3b56b4a8307887bc43a5c2847140c829` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `3a48dd1f3b56b4a8307887bc43a5c2847140c829`. Lihat [hasil retest dan bukti terbaru](#retest-iphone-22aff6b-dan-perbaikan). Rilis dan tag menunggu retest Luna.

Retest Luna pada 29 Des 2026 pukul 05.34–05.41 WIB belum lulus. Privat iPhone Muse menyimpan satu segmen awal lalu terputus, dan pembacaan MP3 gagal saat diulang. Q&A tidak punya cukup bukti untuk dua keputusan. Katalog Groq tidak muncul dari kunci tersimpan meski Tes koneksi berhasil. Luna mengonfirmasi label model yang sama pada Beranda, Privat dan Status, bahasa Privat serta sesi bertahan setelah reload, tujuh segmen cloud berlabel bahasa, 18 kursi tersedia, serta alur duplikat, file kosong dan non-audio, ekspor, sesi dan verifikasi.

- [PR #90](https://github.com/mirzasnowy/recaps/pull/90) memuat katalog dari kunci tersimpan termasuk data browser lama tanpa metadata model. Pemilihan model tidak memicu pemuatan berulang selama kunci dan penyedia sama. Filter menyingkirkan model audio dan moderasi. CI browser memakai respons uji yang mencakup empat ID model teks yang dilaporkan Luna.
- [PR #91](https://github.com/mirzasnowy/recaps/pull/91) memulihkan transkripsi Privat di posisi audio terakhir, memuat decoder MP3 lokal, memakai ulang keluaran encoder Whisper, dan menampilkan bahasa di setiap segmen. Q&A menautkan kelanjutan kutipan yang terpotong oleh jeda. Pembaruan PWA tidak memuat ulang tab ketika transkripsi aktif.

Audio yang disediakan Luna hanya diuji pada laptop dan tidak dimasukkan ke Git atau Mem0. Uji Chromium offline menghentikan worker pada 3,41 detik lalu meneruskan sampai 36,60 detik. Delapan segmen berlabel Indonesia atau Inggris. Q&A mengambil dua cuplikan keputusan dengan awal sekitar 0:06 dan 0:14. Masih ada salah pengenalan kata pada keputusan Indonesia. Ini belum merupakan bukti pada iPhone Muse.

Kandidat 3a48dd1 lulus CI 9 dari 9. Readback E5 memverifikasi marker SHA, keempat image aktif, readiness, dan skema 0012. Smoke HTTPS memastikan worker Whisper versi 9 dan decoder MP3 identik dengan artefak yang dipakai. Registrasi 18 dari 20 kursi dan billing mati. CI browser menguji MP3 mono 24 kHz offline dan reload sesi, serta katalog dari kunci lama dengan transport Groq uji. Akun Groq asli dan iPhone Muse menunggu retest Luna. Uji ulang dari antarmuka staging pada Chromium memakai MP3 yang sama. Delapan segmen dan kedua label bertahan sesudah reload, sesi dan bahasa tetap sama, dua jawaban lokal lengkap termasuk kelanjutan kutipan, dan tidak ada permintaan tulis jaringan.

Luna menguji ulang file yang sama di Muse. Verifikasi segmen dan posisi akhir, reload sesi, lalu tanyakan kedua keputusan. Buka Atur AI dengan koneksi Groq lama tanpa paste ulang, periksa daftar model teks, dan coba pilih model lain. #52 tetap draft hingga Luna menyatakan lulus.


### Retest HP 588ce0f dan tindak lanjut

Staging memakai `22aff6bb9aead70bcd24c3a40069f07fd524cc42` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `22aff6bb9aead70bcd24c3a40069f07fd524cc42`. Lihat [hasil retest dan bukti terbaru](#retest-hp-588ce0f-dan-tindak-lanjut). Rilis dan tag menunggu retest Luna.

Luna menguji Mode Privat pada iPhone menggunakan browser in-app Muse. Pada MP3 mono 24 kHz berdurasi 36,6 detik, dua transkripsi campuran selesai dengan nol segmen dan pilihan bahasa kembali Otomatis. Audio cloud menghasilkan Indonesia dan Inggris dengan timestamp, tetapi tanpa label bahasa. Sampel lain masih kurang bagian Indonesia dan salah mengeja “ringkasan”. Beranda tidak menunjukkan model, Mode Privat menunjukkan Groq dan model pilihan, halaman Status masih menampilkan status lama. Dropdown pada koneksi tersimpan hanya memuat model yang dipilih.

- [PR #87](https://github.com/mirzasnowy/recaps/pull/87) memuat katalog teks penyedia dari koneksi tersimpan. Pemilihan model tersedia tanpa memasukkan ulang kunci. Beranda, Mode Privat dan Status memakai konfigurasi yang sama. Tes koneksi yang pernah berhasil tetap terlihat ketika tes berikutnya gagal sementara.
- [PR #88](https://github.com/mirzasnowy/recaps/pull/88) menyimpan bahasa, status dan segmen per jendela di sesi lokal. Setelah reload, buka sesi yang sama lalu tampilkan hasil yang sudah disimpan atau pesan jika proses terputus. Bila Whisper mengembalikan nol segmen, tampilkan kegagalan dengan langkah pemulihan.
- [PR #89](https://github.com/mirzasnowy/recaps/pull/89) menyimpan label bahasa Whisper pada segmen cloud yang baru dan menampilkannya di transkrip. Pada rentang ucapan yang panjang, satu jeda pendek boleh memisahkan dua bahasa bila keduanya dideteksi dengan yakin. Transkrip lama tetap bisa dibuka. Tidak ada koreksi ejaan manual terhadap audio Luna.

Kandidat 22aff6b lulus CI 9 dari 9 dan sudah terpasang di recaps.id. E5 memverifikasi image, migrasi aditif 0012, readiness, heartbeat worker dan SMTP TLS. Smoke publik memverifikasi HTTPS, worker Whisper versi 8 persis dengan Git, status verifikasi anonim unknown, 18 dari 20 kursi, batas unggah 500.000.000 byte dan billing mati. API lokal lulus 11 tes fokus. CI menjalankan Whisper lokal dengan audio bilingual sintetis dan memeriksa sesi setelah reload. Katalog provider dan ketiga label diuji di browser CI dengan transport provider uji. Satu klip korpus publik di E5 menghasilkan 7 kesalahan dari 29 kata sebelum maupun sesudah; kandidat melaporkan kedua bahasa. Putus SSH mengakhiri benchmark lanjutan. Efek pada MP3 asli Muse, salah eja, dan pilihan model yang diizinkan Groq pada akun Luna masih perlu retest fisik.

Uji ulang pada Muse dengan MP3 yang sama. Periksa pilihan campuran, hasil akhir, dan reload sesi. Unggah ulang audio pada mode Campuran untuk mencocokkan label, isi, dan timestamp dengan rekaman. Buka katalog tanpa paste ulang, pilih salah satu model lain jika penyedia menawarkannya, lalu verifikasi model di Beranda, Privat dan Status. Jalankan gerbang lengkap Luna termasuk registrasi baru, tautan aktivasi/reset dan live dengan izin mikrofon. Diarization #64 tetap terpisah. #52 tetap draft sebelum Luna menyatakan lulus.


### Retest HP c6119f1 dan tindak lanjut

Staging memakai `588ce0fd6f0aa51f835da99f628079f5bb32571a` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `588ce0fd6f0aa51f835da99f628079f5bb32571a`. Lihat [hasil retest dan bukti terbaru](#retest-hp-c6119f1-dan-tindak-lanjut). Rilis dan tag menunggu retest Luna.

Luna mengonfirmasi sisa 18 dari 20 kursi, halaman verifikasi tanpa token, manajemen sesi, Tes koneksi Groq openai/gpt-oss-120b, duplikat, penolakan file non-audio dan file kosong, dua keputusan beserta sitasi, dan jatah AI Recaps 19 dari 50 setelah BYOK. Di HP Luna status BYOK menampilkan Groq dan model aktif. Bukti itu menggantikan status Groq belum diuji. Nama model pada halaman utama dan Privat masih generik saat diuji.

Mode Privat menghasilkan nol segmen sesudah pengguna menekan transkripsi. Audio campuran cloud masih menghasilkan transkrip Inggris dan label umum Pembicara. Pemisahan pembicara #64 tetap terpisah hingga kualitas lulus. File MP3 53,5 MB berisi nol hanya menjadi bukti format rusak.

- [PR #84](https://github.com/mirzasnowy/recaps/pull/84) menampilkan jalur Whisper setelah memilih file. Teks dengan timestamp yang tak bisa dipakai tetap disimpan dengan batas jendela audio asli. Whisper mencoba dekode tanpa timestamp secara terbatas bila perlu. UI menolak hasil kosong, menampilkan jumlah segmen yang disimpan, dan memperjelas pesan audio sunyi atau kegagalan inferensi. Halaman utama dan Privat memperlihatkan model BYOK yang dipilih. Label Privat menjelaskan konfigurasi, dan pemrosesan teks tetap memakai persetujuan.
- [PR #85](https://github.com/mirzasnowy/recaps/pull/85) menyamakan batas dengan konfigurasi API. Browser CI memakai WAV PCM yang terbaca dengan awal berisi suara dan ekor hening. Ukuran 500.000.002 byte ditolak di browser dan API signing mengembalikan 413. File besar tidak dikirim ke staging.
- [PR #86](https://github.com/mirzasnowy/recaps/pull/86) mendeteksi Indonesia atau Inggris di setiap rentang ucapan untuk unggahan yang memilih Campuran Indonesia-Inggris. Waktu segmen kembali ke posisi pada rekaman asli. Otomatis, bahasa tunggal, dan live memakai jalur sebelumnya. Di E5 terisolasi, tiga klip yang dirangkai dari ucapan korpus dengan Whisper Small menghasilkan 74 kesalahan sebelum perubahan dan 24 setelahnya pada 95 kata. RTF per klip kandidat 1,444, 0,788, dan 1,683. SSH memutus pengukuran klip keempat. Hasil tidak mengukur pergantian bahasa dalam satu kalimat atau audio HP Luna.

Kandidat 588ce0f lulus CI 9 dari 9. E5 memverifikasi image, kesiapan privat dan publik, worker, TLS SMTP dan autentikasi. Skema 0011 tetap berlaku. HTTPS beranda, login, register, health dan readiness 200. Sisa 18 dari 20, billing mati, dan status verifikasi anonim unknown. Worker Whisper versi 7 cocok dengan Git. API publik melaporkan batas 500.000.000 byte. Bukti browser laptop dengan viewport HP dan audio sintetis sudah lulus. Retest pada HP dan audio asli Luna masih diperlukan. Deploy selesai sekitar 03.19 WIB, 29-12-2026.

Rujuk gerbang retest sebelumnya untuk tes yang belum ada bukti HP, khususnya register baru, klik tautan aktivasi/reset dan izin mikrofon live. Prioritas retest SHA ini adalah pilih audio bilingual yang sama di Privat, pilih Campuran Indonesia-Inggris, jalankan transkripsi, lalu cocokkan jumlah segmen yang tersimpan, bahasa, dan timestamp. Uji audio yang sama melalui unggahan cloud dengan mode Campuran. Cocokkan label BYOK di kedua halaman dan ulangi pemeriksaan rilis sesuai daftar resmi.


### Retest HP setelah 13fcb78

Riwayat sebelum retest HP pada c6119f1.

Staging memakai `c6119f17adba8ec575b749fbae6a9ae41d96a67e` dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `c6119f17adba8ec575b749fbae6a9ae41d96a67e`. Lihat [hasil retest dan bukti terbaru](#retest-hp-setelah-13fcb78). Rilis dan tag menunggu retest Luna.

Luna menguji dari browser HP 28 Desember 2026 pukul 20.27 sampai 20.40 WIB. Pada 13fcb78, Q&A rapat menjawab kedua keputusan dengan sitasi 0:06 dan 0:15. Tes Groq berhasil dan jatah AI Recaps tetap 19 dari 50 saat BYOK. Lima unggahan, referensi, seluruh unduhan termasuk arsip akun, penghapusan, URL acak, status dan pricing mendapat hasil baik. Pertahankan hasil ini sebagai acuan regresi.

- [PR #78](https://github.com/mirzasnowy/recaps/pull/78) membedakan tautan hilang, alur verifikasi, dan akun yang sedang login. Merapikan receipt saat login atau logout. Pengaturan Akun memuat sesi browser serta pencabutan sesi lain. Dashboard menunggu status akun hingga 1,5 detik sebelum menawarkan mode perangkat agar mode offline tetap dapat dibuka.
- [PR #79](https://github.com/mirzasnowy/recaps/pull/79) menguji kedua keputusan pada teks manual, termasuk keduanya berasal dari satu segmen. Whisper browser menampilkan kegagalan pada audio sunyi dan keluaran kosong. Versi Transformers.js yang dipakai mengasumsikan bahasa Inggris tanpa argumen bahasa. Uji bilingual sebelumnya menghasilkan potongan keliru. Perubahan deteksi memakai prediksi bahasa Whisper sebelum transkripsi tiap jendela dan menyediakan mode campuran Indonesia-Inggris. Model tetap di perangkat.
- [PR #80](https://github.com/mirzasnowy/recaps/pull/80) membandingkan isi untuk unggahan baru dan catatan referensi, termasuk jika namanya diubah. Salinan baru membutuhkan persetujuan eksplisit. Rekaman dan dokumen sebelum migrasi tidak memiliki sidik isi. Tidak ada backfill isi historis.
- [PR #81](https://github.com/mirzasnowy/recaps/pull/81) menampilkan model yang dilaporkan penyedia setelah tes, sembari mempertahankan sumber kunci. Daftar Groq mengikuti API model dan memfilter yang dinyatakan nonaktif. Penolakan izin atau penghentian yang terkonfirmasi disaring per akun dan kunci selama 15 menit. API katalog hanya mengiklankan model aktif. Akses proyek pribadi masih memerlukan respons nyata dari provider.
- [PR #82](https://github.com/mirzasnowy/recaps/pull/82) menjalankan deteksi bahasa per jendela pada ASR cloud untuk mode campuran. Bahasa rapat dipakai sebagai arahan ringkasan. Tugas yang tampak sama dipertahankan jika pemilik atau tenggatnya berbeda.
- [PR #83](https://github.com/mirzasnowy/recaps/pull/83) menetapkan TLS minimum 1.2 untuk probe dan membatasi pesan kegagalan penyedia pada Q&A. CodeQL memeriksa kandidat gabungan.
- Gabungan awal lulus 62 uji API fokus. CI browser kandidat menguji registrasi dengan inbox simulasi, klik verifikasi, reset sekali pakai, sesi, provider simulasi, duplikat, file kosong/salah format/besar, mikrofon ditolak dan mikrofon simulasi. Tes Whisper offline memakai WAV sintetis bilingual dan mikrofon Inggris. Bukti provider asli dan perangkat HP menunggu Luna. Migrasi 0010 ke 0011, baca dengan image lama, dan restore dump fixture lulus di database E5 terisolasi.

#### Kapasitas dan privasi

Lab E5 terisolasi memakai Redis, Postgres, API dan worker Whisper Small terpisah dari staging. Satu CPU dan 3 GiB RAM per kontainer API dan worker. Uji dengan klip 20 detik dan 18 detik baca terjadwal per tingkat. Tidak ada trafik beban publik dan tidak ada panggilan Groq.

| Target baca/dtk | Baca | Laju sepanjang alur/dtk | p95 baca ms | CPU API dan klien | Unggahan serentak | Puncak antrean | Alur detik |
|---|---|---|---|---|---|---|---|
| 4 | 72 | 3,91 | 66,0 | 26,9% | 1 | 0 | 18,05 |
| 6 | 108 | 3,35 | 6,7 | 16,1% | 2 | 1 | 31,93 |
| 8 | 144 | 3,39 | 7,5 | 6,4% | 3 | 2 | 42,09 |

324 permintaan baca dan enam alur login, unggah, Whisper, dan Q&A ekstraktif dengan sitasi selesai tanpa error atau OOM. API mencapai 2.373,7 MiB dan worker sekitar 2.028,4 MiB. Enam transkrip uji stabil, akses lintas akun ditolak 404. Bukti laboratorium sebelum perubahan akhir worker browser. Angka ini mengukur beban terbatas. Titik tumbang, challenge/WAF, penghentian biaya mutlak dan kapasitas produksi belum dibuktikan. Alarm 429 firing/resolved sudah dikonfirmasi operator saat latihan terpisah sebelumnya. Receipt yang dibaca saat pengujian menunjukkan SGD 4,6944 dari ambang 50 dengan jeda laporan.

#### Gerbang berikutnya

Kandidat #52 draft dan CI 9 dari 9. E5 memasang image kandidat dan migrasi aditif 0011. Readiness, worker, TLS SMTP dan HTTPS publik diverifikasi. Sisa 18 dari 20 kursi dan billing mati. Hash worker Privat cocok dengan sumber di Git, dan status verifikasi anonim adalah unknown. Deploy selesai sekitar 00.12 WIB, 29-12-2026. Satu proses build lama dihentikan setelah identitasnya diverifikasi. Aturan SSH sementara dipulihkan. Retest Luna belum dijalankan pada SHA baru.

Setelah ada kandidat yang siap diretest, jalankan dari browser HP dengan akun uji. Daftar baru, klik verifikasi dan tes reset satu kali, masuk, sesi lain, akses langsung halaman verifikasi, tes Groq serta cocokkan model yang merespons, unggah ulang file dengan nama berbeda, ulang referensi, unggah bilingual di Privat dan tanya dua keputusan teks, uji ringkasan Indonesia dan pemilik tugas, uji file salah/kosong/besar, izin mikrofon ditolak lalu rekam live. Uji ulang regresi alur inti dan catat tiap hasil. Diarization #64 terpisah. Hanya Luna meluluskan #52 untuk main dan tag.


### Kapasitas dan retest Luna

Riwayat pengujian pada 13fcb78.

Staging memakai `13fcb78c87829b502385d9853abc6202a0e0ffe4` dari [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52). Lihat [bukti kapasitas dan retest Luna](handover.md#kapasitas-dan-retest-luna). Rilis dan tag menunggu retest Luna.

Luna belum meluluskan afe57d5 pada 28 Desember 2026. [PR #75](https://github.com/mirzasnowy/recaps/pull/75) memisahkan pertanyaan keputusan pertama dan kedua, memeriksa kelengkapan bukti dan mencoba kembali bagian yang hilang. Mode Privat mengikuti label penyedia akun. Tes koneksi tersimpan dapat dipanggil tanpa menempel ulang kunci. [PR #76](https://github.com/mirzasnowy/recaps/pull/76) memisahkan kuota pertanyaan dengan kunci sendiri dari hitungan AI Recaps. [PR #77](https://github.com/mirzasnowy/recaps/pull/77) menambahkan pembatas unggah, penundaan otomatis, saklar dan sinyal HTTP 429. Ketiganya masuk kandidat setelah CI. Tree build 3af38c3 cocok dengan kandidat. #52 tetap draft, 9 dari 9 pemeriksaan hijau. #64 terpisah.

Pada 28 Desember 2026 sekitar 20.14 WIB, aktivasi kandidat memeriksa kecocokan image, readiness privat dan publik, heartbeat worker, TLS dan autentikasi SMTP. Antrean kosong sebelum aktivasi, cadangan terkini dan tidak ada migrasi. HTTPS publik untuk beranda, login, register, health dan readiness menjawab 200. Sisa 18 dari 20 kursi, billing tertutup, endpoint metrik dan administrasi storage 404. Aturan SSH sementara dipulihkan.

#### Bukti kandidat

- [CI browser](https://github.com/mirzasnowy/recaps/actions/runs/52291036124/job/161714398262) lulus 35 tes tampilan, 10 preview, satu skenario kandidat dan satu uji Whisper lokal. Satu preview memerlukan WAV eksternal dan dilewati. Skenario kandidat memakai akun baru, inbox dan penyedia simulasi, ASR deterministik serta mikrofon Chromium simulasi. Mencakup verifikasi, reset, kuota, penolakan mikrofon, transkrip live, jawaban dengan sitasi, stop, data tersimpan, ekspor dan penghapusan. Audio kosong, tipe salah dan terlalu besar ditolak. Ekspor sebelum selesai nonaktif. Unggah berulang memunculkan peringatan. Catatan duplikat diterima sebagai dokumen baru.
- Paket Gratis memberi 300 menit dan 50 permintaan AI Recaps sekali. CI menguji pertanyaan dengan BYOK tidak mengurangi sisa kuota, termasuk saat 50 sudah terpakai. Tanpa BYOK, satu pertanyaan menambah hitungan satu, tetap setelah reload, dan ditolak saat habis. Token BYOK dicatat. Biaya transkripsi, batas paket dan pembatas permintaan tetap berlaku. Tidak ada kunci LLM terkelola aktif di E5 saat pemeriksaan. Jawaban ekstraktif harus ditandai.
- [CI API](https://github.com/mirzasnowy/recaps/actions/runs/52291036124/job/161714398298) mencakup pemulihan dump ke basis data pengujian kosong dan pemeriksaan kompatibilitas rollback. Pemeriksaan data yang sengaja diubah mengharapkan penolakan. Lokal 56 tes fokus lulus setelah proses bersih dengan tes penghapusan lebih dahulu. Urutan awal gagal karena pemeriksaan seluruh direktori melihat file akun fixture lain. Empat tes data akun juga lulus sendiri. Cakupan termasuk isolasi pemilik, kuota, format dan ukuran, kredensial fiktif, log dan sesi live. Tidak ada eksploitasi atau pengujian beban publik.

#### Lab E5 terisolasi

Jaringan tanpa port dan egress, data sementara, image kandidat, dua proses API, satu worker RQ, PostgreSQL dan Redis terpisah dari staging. Trafik baca terjadwal bersamaan dengan satu login, unggah, transkripsi, Q&A dan pemeriksaan penolakan akun kedua per tahap. Penyimpanan file lokal. CPU dan RAM mencakup API, worker dan klien uji dalam satu cgroup, di luar database dan Redis. Kedalaman antrean diambil saat sampel baca.

| Target baca per detik | Baca | Error baca | p95 baca ms | CPU satu inti | RAM sampel MiB | Antrean puncak | Alur detik |
|---|---|---|---|---|---|---|---|
| 1 | 10 | 0 | 7,7 | 10,3% | 359,6 | 0 | 1,08 |
| 2 | 20 | 0 | 5,7 | 10,5% | 361,5 | 0 | 1,06 |
| 4 | 40 | 0 | 6,9 | 11,4% | 362,1 | 0 | 1,04 |

Angka di tabel dari satu run lengkap setelah putus SSH pada percobaan awal. ASR deterministik dan Q&A ekstraktif. Token verifikasi ulang ditolak 400. Akun kedua mendapat 404 untuk rapat dan transkrip. Sesudah 15 pembuatan rapat, nomor 16 mendapat 429. Redis mencatat alamat klien lab, template endpoint dan ID request yang cocok dalam buffer privat maksimal 500 entri, TTL 600 detik. Saat detik 62 permintaan diterima kembali 201. Dengan enam job menunggu, rapat baru mendapat 503, baca dan health tetap 200. Saat nol, kembali 201. Tiga transkrip sama, nol OOM, tanpa restart. Penundaan saat kedalaman mencapai enam adalah pemeriksaan sebelum menerima pekerjaan baru. Pekerjaan yang sudah diterima tetap dapat selesai.

#### Whisper Small dengan worker terpisah

Pada uji awal gabungan, batas berhenti lab 2.520 MiB terlewati pada tahap kedua dengan 2.698,8 MiB. Pengukuran berikutnya mengikuti pemisahan API dan worker staging, masing-masing maksimal 3 GiB dan dibatasi satu CPU untuk lab. Angka berikut dari satu run lengkap dengan Whisper Small dan embedding E5 lokal, audio uji 20 detik yang sama pada tiap tahap, 18 detik baca terjadwal per tahap. Laju aktual dihitung hingga alur pengguna dan baca selesai. Karena alur pertama berlangsung lebih lama, rata-ratanya kurang dari target.

| Target | Aktual baca/detik | Baca | Error baca | p95 baca ms | CPU API dan klien | RAM sampel API MiB | Antrean puncak | Alur detik |
|---|---|---|---|---|---|---|---|---|
| 1 | 0,82 | 18 | 0 | 73,4 | 21,0% | 281,0 | 0 | 21,63 |
| 2 | 2,00 | 36 | 0 | 19,8 | 23,1% | 2.075,0 | 0 | 15,47 |
| 4 | 4,00 | 72 | 0 | 6,4 | 4,8% | 1.987,7 | 0 | 11,93 |

Worker memakai sekitar 36,6 detik CPU kumulatif pada sampel terakhir. Puncak cgroup API 2.311,3 MiB dan worker 2.115,6 MiB, tanpa OOM. Login, unggah, proses dan Q&A menghasilkan jawaban ekstraktif beserta sitasi pada ketiga tahap. Masing-masing satu segmen, transkrip tetap sama saat dibaca ulang, akses akun kedua 404. Antrean staging tetap nol saat dicek awal dan akhir. Jangkauan hanya satu unggahan per tahap. Tidak mengukur akurasi, banyak unggahan bersamaan, perangkat HP, Groq asli atau lalu lintas melalui internet.

#### Pemantauan dan batas bukti

Grafana E5 permanen awalnya tanpa SMTP. Setelah perubahan, login relay TLS berhasil, SMTP aktif, delapan aturan dimuat, Prometheus membaca jumlah 429 dan audit Loki sehat. Pertahankan override docker-compose.monitoring.email.yml dan berkas privat operator saat membuat ulang Grafana. Alarm memeriksa minimal 30 respons 429 selama jendela 10 menit dari maksimum 2.000 baris log, kondisi bertahan dua menit. Kuota juga bisa menghasilkan 429. Latihan pertama terputus dan operator belum menerima email. Pada pengulangan di Grafana terisolasi dengan aturan kandidat dan metrik sintetis 0, 30, lalu 0, webhook merekam firing dan resolved untuk Sustained request throttling. Operator mengonfirmasi kedua email masuk. Tidak membanjiri staging untuk memicu alarm. Rantai penuh dari trafik nyata hingga inbox belum diuji.

Dua receipt biaya Recaps menunjukkan SGD 4,6944 dari ambang anggaran 50. Angka tertunda dan tidak membuktikan biaya marginal nol. Timer biaya, observasi, backup aktif. Receipt backup berumur sekitar 17 jam. CPU belum dibatasi pada container staging, RAM API, worker dan stream masing-masing 3 GiB. RQ timeout tiga jam. Kontrol cloud_ingest_enabled, cloud_live_enabled dan cloud_ask_enabled memerlukan muat ulang konfigurasi. Tidak ada bukti WAF, challenge otomatis, pemutusan biaya OCI, pemulihan penuh SHA ini di luar host, atau pengalihan berdasarkan CPU atau RAM. Titik tumbang dan kapasitas produksi belum diketahui.

#### Langkah Luna

Uji dari browser HP dengan kunci sendiri tetap di browser. Klik Tes koneksi tersimpan. Tanya keputusan pertama dan kedua di rapat serta Mode Privat. Cocokkan kutipan dan waktu masing-masing pada sumber. Cek penyedia, pemakaian, reload dan login ulang. Uji mikrofon fisik, Tanya AI live dan stop hingga tersimpan. Ulangi alur browser lengkap di bawah, dari daftar hingga hapus data uji sendiri. Catat gagal atau belum teruji per langkah tanpa data privat. Hanya Luna meluluskan kandidat, lalu baru pertimbangkan main dan tag.


### Retest Q&A dan koneksi LLM

Riwayat pada afe57d5. Instruksi di bawah memakai SHA lama. Pakai kandidat terbaru di atas.

Staging memakai `afe57d5280a11a58f967f8756dae74f410499dea` dari [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52). Lihat [retest Q&A dan pemakaian kunci yang sama](handover.md#retest-qa-dan-koneksi-llm). Rilis dan tag menunggu retest Luna.

- Pada 7ec19b3, Luna mengonfirmasi daftar, penahanan verifikasi, kirim ulang, email aktivasi asli, onboarding, daftar model, simpan kunci, transkrip tanpa reload, referensi, dan unduhan rapat. Hasil Q&A dua keputusan masih tidak lengkap. Tes koneksi kurang jelas, label penyedia lama masih muncul, pengguna yang sudah verifikasi dapat kembali ke layar tunggu, dan URL rapat hilang dapat menggantung.
- [PR #73](https://github.com/mirzasnowy/recaps/pull/73) dan [PR #74](https://github.com/mirzasnowy/recaps/pull/74) memperbaiki resolusi kunci, status, jawaban dengan sitasi, dan kondisi unggah serta unduh. Di pengaturan akun, daftar model dimuat otomatis setelah kunci diisi. Simpan nonaktif tanpa kunci dan pilihan model yang tersedia. Simpan juga menjalankan satu generasi singkat dan menampilkan hasilnya. Satu model dan penyedia pilihan akun dipakai oleh ringkasan, tugas, pertanyaan rapat, referensi, live, dan Mode Privat saat masuk. Browser menyimpan kunci dan metadata terenkripsi sesuai pilihan. Jika server punya kunci, Recaps mencobanya dahulu. Jika server gagal, permintaan memakai kunci browser yang tersedia. Jika tidak ada kunci, jawaban dari pencarian kutipan diberi label ekstraktif. Pemrosesan Mode Privat memakai potongan teks yang disetujui, tanpa menyimpan isi rapat privat ke riwayat Q&A cloud.
- Q&A rapat pendek membaca transkrip lengkap sesuai urutan waktu. Kalau model melewatkan bagian yang diminta atau formatnya salah, Recaps mencoba sekali lagi dengan instruksi terukur. Referensi dan timestamp divalidasi terhadap kutipan sumber. Uji regresi memakai dua keputusan pada detik keenam dan kelima belas. Validasi kutipan mengurangi sitasi meleset dan masih perlu review kualitas jawaban pada data manusia.
- Pada 15:23 WIB, E5 mencatat dua akun publik terverifikasi. Akun yang dilaporkan menunggu sejak 14:19:27 tercatat sukses verifikasi pada 14:24:19 WIB. Akun kedua terverifikasi 14:57:48 WIB. Sisa 18 dari 20 cocok dengan dua akun terverifikasi dan timer aktif. Belum ada bukti kursi macet pada kedua akun itu. Uji terisolasi mengecek kursi bebas tepat saat satu jam sebelum penghapusan dan penghapusan hanya akun pending kedaluwarsa. UI memeriksa ulang saat tab aktif dan saat reservasi terdekat habis. Data akun staging tidak diubah untuk uji ini.
- [CI kandidat](https://github.com/mirzasnowy/recaps/pull/52/checks) menjalankan inbox simulasi, transport provider simulasi, ASR cloud deterministik dengan audio sintetis, Whisper browser offline dan penolakan mikrofon. Pada [run browser PR #74](https://github.com/mirzasnowy/recaps/actions/runs/52259119451/job/161608380415), 35 uji tampilan, 10 uji preview, satu alur akun serta AI lengkap, dan satu uji Whisper lokal lulus. Cakupan mencakup kunci server dan browser, server gagal, konfigurasi server hilang, tanpa kunci, reload dan login ulang, sumber Q&A, referensi, live, unggah salah format/kosong/kelebihan ukuran, unduhan dan hapus. Peringatan unggahan ulang melihat metadata file terakhir di tab. Referensi bernama sama tetap menjadi arsip terpisah.
- BELUM TERUJI pada SHA ini di browser HP. Generasi Groq asli untuk kedua tipe penyimpanan, fallback ketika Groq atau penyimpanan server gagal, kualitas pada audio manusia, izin mikrofon fisik, live interaktif, dan unduhan semua data melalui browser Luna. Rilis menunggu Luna mengulang alur dari register UI melalui simpan model sampai cleanup. PR #52 tetap draft. PR #64 tetap terpisah, diarization belum aktif. Billing tetap mati.

**Prompt retest Luna**

> Uji kandidat afe57d5280a1 di recaps.id dari browser HP bersih. Daftar lewat UI dan catat perubahan kursi, layar cek email, kirim ulang setelah 30 detik, identitas pengirim, klik link, login, dan reset kata sandi. Ulang link yang sudah dipakai dan pastikan kata sandi lama ditolak.
>
> Uji satu bidang kunci dengan label sesuai penyedia. Pastikan dropdown terisi otomatis tanpa klik, Simpan nonaktif sebelum ada kunci, dan kunci browser tetap terhubung setelah reload dan login ulang. Uji simpan server juga. Bukti jawaban mencantumkan penyedia, model, sumber kunci, dan usage. Uji dua keputusan (detik keenam dan kelima belas), pertanyaan dua bagian, pertanyaan panjang, serta pertanyaan yang jawabannya tidak ada. Cocokkan setiap sitasi.
>
> Unggah audio pendek, panjang, dan bilingual beberapa suara. Cek transkrip tanpa reload, ringkasan, tugas dan pemilik, referensi sebelum/sesudah dihapus, Tanya AI dengan mikrofon saat rapat berjalan, simpan live, rekam/unggah Mode Privat, dan pemulihan izin mikrofon. Cek file salah format/kosong/terlalu besar, ekspor TXT/MD/PDF/JSON dan semua data, kuota, penghapusan akun uji, dan URL lama. Catat PASS, FAIL, atau BELUM TERUJI per langkah beserta blocker. Jangan salin key, kata sandi, isi rapat, atau tautan email ke laporan. Hanya Luna yang memberi keputusan lulus untuk #52. PR #64 tetap terpisah.


### Feedback verifikasi Luna

Riwayat sebelum retest Q&A dan penyimpanan kunci.

Staging memakai `7ec19b37d9af509e200cef923724337b03f03f07` dari [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52). Lihat [feedback verifikasi Luna](handover.md#feedback-verifikasi-luna). Rilis dan tag menunggu retest Luna.

- Temuan pada staging sebelumnya. Tautan verifikasi ditolak, akun tetap tertahan, halaman tunggu tidak menyediakan kirim ulang, dan navigasi dapat kembali ke formulir daftar. Dicatat bersama bukti dan perbaikan pada [PR #72](https://github.com/mirzasnowy/recaps/pull/72).
- Halaman `/verify-email` tetap menjadi tujuan pada reload atau saat membuka daftar, masuk, onboarding dan ruang kerja sebelum berhasil verifikasi. Tautan lama masih diarahkan ke sana. Cookie kuitansi tidak membuka sesi akun. Jika verifikasi dilakukan dari browser lain, tombol cek status atau polling mengenali hasilnya. Halaman baru menawarkan masuk setelah backend menyatakan email terverifikasi.
- Kirim ulang tersedia segera. Jeda antarpercobaan 30 detik. Tautan sebelumnya tetap berlaku bila SMTP gagal. Tautan baru menggunakan sisa waktu reservasi yang sama. Setelah reservasi habis, pengguna dapat meminta kursi baru dari halaman tunggu. Batas 20 dan pembersihan satu jam tetap berlaku.
- [CI kandidat](https://github.com/mirzasnowy/recaps/pull/52/checks) mencakup inbox terisolasi, reload dan navigasi langsung, kirim ulang, penolakan tautan lama, perpanjangan melalui reservasi baru, dan verifikasi dari browser kedua. Uji publik memeriksa HTTPS, halaman tunggu, status tanpa autentikasi dan cap kursi. Luna menguji ulang link asli dari inbox, kirim ulang, dan status setelah verifikasi. Jangan merge main atau tag sebelum tes itu lulus.


### Uji ulang koneksi AI

Riwayat kandidat sebelum perbaikan halaman verifikasi.

Staging memakai `07654ea5ddb96afbd3abbe675327b58298e541ff` dari [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52). Lihat [uji ulang koneksi AI](handover.md#uji-ulang-koneksi-ai). Rilis dan tag menunggu retest Luna.

- [PR #70](https://github.com/mirzasnowy/recaps/pull/70) menggabungkan pengaturan teks ke Ringkasan & tanya jawab. Satu koneksi per akun memakai penyedia dan model pilihan untuk ringkasan, tugas, pertanyaan rapat, referensi, dan live. Koneksi Groq yang sebelumnya tersimpan beralih ke model awal yang sama dengan tes browser Luna, `openai/gpt-oss-20b`, dan perlu dites ulang. PR #71 menambahkan dropdown yang mengambil model dari API penyedia memakai kunci yang sama. Gemini membaca katalog native, OpenRouter mengikuti filter akun dan Claude mengikuti pagination di Mode Privat. Katalog Groq asli mengembalikan HTTP 200 dengan model GPT OSS tersedia dan model lama tidak ada. Tidak ada generasi berbayar dari pemeriksaan katalog. Penyedia OpenAI dan penyedia kompatibel tersedia sesuai daftar konfigurasi. Server lain bisa ditambahkan oleh operator lewat konfigurasi backend. Transkripsi cloud memakai ASR Recaps. Whisper browser tetap tersedia untuk Mode Privat.
- Kunci tersimpan secara default di IndexedDB dengan AES-GCM dan CryptoKey non-ekstraktabel. Untuk teks cloud, browser mengirim kunci melalui HTTPS pada permintaan itu saja. Worker menuntaskan transkrip dan browser meminta ringkasan setelah halaman rapat dibuka. Alternatifnya, kunci terenkripsi per akun di server mendukung pemrosesan di latar belakang. Di perangkat lain mode browser perlu kunci di perangkat itu. API mengembalikan metadata dan empat karakter terakhir. Pemilik dapat mengganti atau menghapus kunci.
- Tes koneksi memakai endpoint chat dan model yang dipakai semua alur LLM. Kegagalan penyedia tidak mengganti hasil menjadi kutipan. Ringkasan lama yang berbasis kutipan diberi tanda. Q&A mencari sumber tiap bagian, dan timestamp berasal dari segmen yang menyimpan kutipan. Nama pemilik tugas dan tenggat tanpa dukungan teks dikosongkan.
- [CI kandidat](https://github.com/mirzasnowy/recaps/pull/52/checks) dan pengujian browser memakai provider simulasi, inbox lokal, tiga suara sintetis dan ASR cloud deterministik. Whisper browser dijalankan offline untuk Mode Privat. E5 menguji migrasi 0010, dua penyimpanan kunci, perebutan kursi terakhir, pengecualian QA, dan PDF secara terisolasi. Staging memakai batas 20 dengan reservasi satu jam dan pengirim Recaps no-reply. Akun QA terdahulu dinonaktifkan dan ditandai internal. Tiga catatan Q&A tetap di ID lama. Alamat QA tersedia untuk pendaftaran baru. Chromium publik memeriksa sisa 20 kursi, formulir dan tenggat satu jam.
- Luna mengulangi email aktivasi dan reset dari inbox asli, tes Groq dan reload lalu login ulang, unggah audio asli bilingual, ringkasan, tugas, Q&A dua bagian dengan timestamp dan not-found, live, Mode Privat, referensi, ekspor, kuota, dan hapus data uji. Jangan gabungkan [PR #64](https://github.com/mirzasnowy/recaps/pull/64). Diarization belum aktif. Jangan mengoreksi ucapan tanpa bukti audio. Jangan merge main atau tag sebelum Luna lulus pada SHA ini.

### QA 28 Desember 2026

Riwayat kandidat sebelumnya.

Kandidat [#52](https://github.com/mirzasnowy/recaps/pull/52) di staging publik memakai `b9b36c8209ece22240cd738abec768ff3488813c`. [Perbaikan QA 28 Desember](handover.md#qa-28-desember-2026) mencakup verifikasi sebelum masuk, Groq per akun, unduhan, paket dan pemulihan mikrofon. Kuota publik tetap 20 termasuk reservasi satu jam. Billing mati. [Diarization #64](https://github.com/mirzasnowy/recaps/pull/64) masih terpisah dan belum aktif. Tahan main dan tag sampai Luna lulus pada SHA ini.

- [#60](https://github.com/mirzasnowy/recaps/pull/60) menahan pendaftar di halaman cek email. [#61](https://github.com/mirzasnowy/recaps/pull/61) menyimpan kunci Groq terenkripsi per akun. Pengguna dapat menguji, mengganti dan menghapusnya di Pengaturan, Atur AI. Kunci perangkat privat tetap terpisah. Ringkasan dan tugas, pertanyaan rapat, referensi serta live menggunakan Groq saat kunci akun tersimpan. Periksa model dan pemakaian token. Kegagalan provider harus terlihat. [#66](https://github.com/mirzasnowy/recaps/pull/66) menjaga hasil Groq saat transkrip dikoreksi lokal dan menandai perbedaan versi tanpa mengirim ulang isi edit.
- [#62](https://github.com/mirzasnowy/recaps/pull/62) menambah unduhan PDF langsung dan JSON rapat. [#63](https://github.com/mirzasnowy/recaps/pull/63) memakai angka paket dari backend dan memberi langkah pemulihan izin mikrofon. Gratis 300 menit, 90 menit per rapat dan 50 pertanyaan untuk kredit pengantar. Plus 1.500 menit, 180 menit per rapat dan 500 pertanyaan per hari. Harga rencana Rp99.000 per bulan. Pembayaran tetap ditutup. Belum ada klaim akurasi transkripsi kata spesifik atau mutu ringkasan manusia.
- [CI #52](https://github.com/mirzasnowy/recaps/pull/52/checks) dan [lab browser #65](https://github.com/mirzasnowy/recaps/pull/65/checks) lulus pada revisi yang diuji. Lab terisolasi menjalankan akun baru, reservasi dan penghapusan setelah usia disimulasikan lewat satu jam, verifikasi dan reset sekali pakai, login ulang, kunci dummy, unggahan pendek dan panjang serta tiga suara sintetis, tanya dua bagian dan penolakan, sesi live, referensi sebelum dan sesudah hapus, bukti unduhan, batas kuota, isolasi dua akun dan penghapusan data uji. Email memakai kotak surat berkas dan transport Groq disimulasikan. ASR cloud di CI deterministik. Mode Privat menjalankan unggah dan rekam di browser dengan Whisper offline, tanya jawab lokal, dan hapus data. Ini belum menguji akses Gmail atau Groq asli.
- E5 memakai skema `0009_groq_credentials`. PostgreSQL terisolasi memeriksa migrasi, kursi terakhir, kedaluwarsa, pengecualian QA, kunci terenkripsi dan penghapusan otomatis kunci saat akun uji dihapus. Pengirim akun Recaps no-reply terpisah dari alarm Grafana. Readiness privat dan publik, autentikasi SMTP lewat TLS, heartbeat worker, dan image keempat layanan terverifikasi. Chromium publik menampilkan formulir serta sisa 19 dari 20 kursi saat smoke. Lindungi kunci enkripsi akun di E5 dan pertahankan saat pemulihan. Backup basis data saja tidak memulihkan kunci. Untuk rollback, kembalikan konfigurasi Compose dan image versi terakhir yang sehat. Pertahankan tabel tambahan dan kunci. Jangan menjalankan downgrade atau memindahkan data pengguna.
- [#64](https://github.com/mirzasnowy/recaps/pull/64) di `eefa5a9` terpisah dari deploy. Data manusia publik [AMI](https://groups.inf.ed.ac.uk/ami/corpus/) Mix-Headset dan [anotasi only_words](https://github.com/BUTSpeechFIT/AMI-diarization-setup/tree/main/only_words/rttms/test), E5 tanpa jaringan dalam kontainer. ES2004a 4 orang menjadi 5 label, DER 20,57%. IS1009a 4 menjadi 8, DER 27,47%. EN2002c 180 detik pertama 3 menjadi 3, DER 23,28%. Toleransi nol, overlap dihitung. Uji Whisper Small pada cuplikan terakhir 44,2 detik, RSS puncak 848 MiB, 37 segmen, 220 dari 237 kata berlabel. Belum membuktikan ketepatan kata, rapat campuran bahasa, atau kestabilan penutur pada durasi panjang. Jangan menyimpan audio atau bobot di repo.
- Luna menguji dari browser internet dengan akun baru dan inbox asli. Periksa pengirim, klik aktivasi dan reset, kata sandi lama ditolak, kunci Groq asli tetap terhubung setelah login ulang, audio pendek/panjang/tiga suara campuran, koreksi angka dan nama berdasarkan audio, pemilik tugas, dua jawaban serta timestamp, not-found, live, Privat, referensi, file unduhan dan hapus. Gunakan hanya data QA yang boleh dihapus. Hentikan setelah deploy dan tunggu hasil. Jika ada blocker, lanjutkan PR kecil kandidat. Jangan merge #21.

### Pendaftaran publik 20 kursi

Riwayat #59 sebelum perbaikan QA 28 Desember.

Staging publik dan [kandidat #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `39d31846daff924d8e08f5a9afc050cd2f4a4e71`. [#59](https://github.com/mirzasnowy/recaps/pull/59) membuka maksimal 20 kursi publik. Akun publik terverifikasi dan reservasi berumur kurang dari satu jam memakai kursi. Akun internal dikecualikan. [CI kandidat](https://github.com/mirzasnowy/recaps/pull/52/checks) lulus 9/9. Tunggu uji ulang Luna sebelum merge main dan tag. [Bukti dan cara menutup pendaftaran](handover.md#pendaftaran-publik-20-kursi).

- UI publik menampilkan formulir, tenggat satu jam dan jumlah kursi tersisa dari API. Kuota diterapkan dalam transaksi basis data untuk pendaftaran sandi dan Google. Akun publik yang belum terverifikasi berhenti memakai kursi tepat satu jam sejak daftar. Verifikasi terlambat ditolak. Timer membersihkan akun yang kedaluwarsa setiap menit. Alamat yang sama dapat langsung didaftarkan kembali. Aktivasi dan reset memakai tautan sekali pakai dengan masa berlaku satu jam.
- PR #59 lulus 6/6. Ruff dan 19 tes akun lokal lulus. PostgreSQL terisolasi di E5 membuktikan migrasi, hanya satu pemenang untuk kursi terakhir, penghapusan reservasi kedaluwarsa dan pengecualian QA. Basis data staging sebelumnya hanya berisi satu akun QA. Penanda internal dan pengembalian alamat uji diterapkan ke ID lama dengan jumlah rapat diperiksa. Sesi dan tautan uji lama dicabut. Akun pendaftaran publik baru mendapat ID sendiri.
- Skema staging `0008_internal_accounts`. API, worker, stream, readiness, TLS dan autentikasi SMTP diperiksa. Chromium publik membaca formulir dan jumlah kursi saat deploy. Untuk menutup pendaftaran, setel `REGISTRATION_ENABLED=false` di berkas lingkungan staging dan buat ulang layanan API dengan proyek dan file Compose staging aktif. Periksa opsi publik dan penolakan pendaftaran. Billing tetap mati.
- Berhenti sesudah deploy. Luna mendaftar dari awal lewat halaman register, membuka aktivasi dari inbox, login, meminta reset, membuka tautan lalu login ulang. Ulangi unggah bilingual, hasil tanpa reload, ringkasan, aksi, kedua bagian Q&A beserta kutipan, posisi waktu, ekspor dan hapus. Bukti inbox baru menunggu Luna. Tahan #52 dan tag sampai Luna lulus pada SHA ini. Jika ada blocker, lanjut PR kandidat berikutnya. Perbaikan ringkasan, riwayat Q&A, JSON dan diarization tetap batch berikutnya.

### Uji ulang Luna

Riwayat sebelum pendaftaran publik #59.

28 Desember 2026 WIB. [#52](https://github.com/mirzasnowy/recaps/pull/52) masih draft di `476d9b8377b3a901a3c4b6eec960da355a5ebb80`. Staging publik memakai revisi ini. [#58](https://github.com/mirzasnowy/recaps/pull/58) `6587cc4` lulus 6/6, di-squash ke kandidat dan tree diperiksa identik. [CI kandidat](https://github.com/mirzasnowy/recaps/pull/52/checks) lulus 9/9, termasuk CodeQL. Main dan tag tetap ditahan sampai Luna menyatakan lulus untuk revisi ini.

- [#57](https://github.com/mirzasnowy/recaps/pull/57) lulus 6/6, tetapi [CodeQL di #52](https://github.com/mirzasnowy/recaps/runs/161286780926) gagal pada `3829365`. #58 menormalkan spasi sebelum memisahkan klausa. Ruff dan 14 tes lokal lulus termasuk spasi berulang dan sitasi dua segmen. Tidak ada migrasi, perubahan UI atau email tambahan.
- Rerun CI web pada PR #58 lulus pada SHA yang sama sesudah timeout kutipan PDF demo. Uji demo lokal juga lulus. Kegagalan awal dicatat sebagai batas reliabilitas tes.
- API, stream dan worker memakai image `sha256:d4b6b2bd11d6547f07bd4f5605733ee6534954ac5fec8cff90f4f2bf34ddcfc6` dari perubahan satu berkas runtime di atas image sebelumnya. Web tetap pada image #57. Hash sumber, pemisah klausa di container, heartbeat, readiness privat dan publik, HTTPS dan redirect diperiksa. SSH sementara ditutup. Untuk rollback gunakan paket `3829365` dengan konfigurasi staging yang sama, ulangi pemeriksaan dan perhatikan temuan CodeQL lama.
- Luna menemukan hasil transkrip dan ekspor tertunda hingga reload, pertanyaan majemuk dijawab sebagian serta sitasi memakai awal potongan gabungan pada audio bilingual 37 detik. Web sekarang meminta hasil final saat status selesai. Q&A membagi klausa tanya dan menautkan kutipan ke waktu segmen sumber. Tes lokal memakai fixture, 146 tes API lulus dan satu dilewati, tiga tes browser lulus. Contoh dua sitasi di detik 6 dan 20 berasal dari fixture.
- Bukti historis #57 pada 3829365. Build lokal E5 memakai dependensi image sebelumnya, tanpa perubahan skema. Image ID API `sha256:7e018c301ec3f7a5f5d8d0b0fa2965b1d366cb86b848590327634304f1780dd9` dan web `sha256:4c47744636e79e350a9a81d80b5729221b3832e9b8baf3d11de104da8c2ea6b3`. Cek readiness publik dan privat, stream, heartbeat worker dan login HTTPS lulus. Saat itu rollback memakai pasangan image sebelumnya `25b80c9` pada konfigurasi staging yang sama dan ulang pemeriksaan kesehatan. Pertahankan relay akun selama uji.
- API staging memakai SMTP OCI melalui STARTTLS. Akun QA yang sama dipindah ke inbox operator sesuai izin. Relay menerima satu aktivasi saat #57. Jangan kirim ulang atau menyimpulkan tautan berhasil tanpa konfirmasi. Bukti inbox lama dari lab terpisah. Luna perlu membuka aktivasi, meminta reset, membuka tautan dan login ulang. Jangan menyimpan tautan atau kode. Ulangi unggahan bilingual, cek transkrip dan ekspor tanpa reload, ringkasan, aksi, jawaban kedua klausa, waktu dan posisi lompat tiap kutipan, ekspor dan hapus. Hapus akun QA setelah uji selesai.
- Tunggu hasil Luna di [#22](https://github.com/mirzasnowy/recaps/issues/22). Bila ada blocker, perbaiki melalui PR kandidat berikutnya. Hanya jika Luna menyatakan lulus, periksa SHA, CI dan efek CD sebelum merge #52 serta tag. Undangan, pendaftaran publik dan billing tetap ditahan. Batch selanjutnya mencakup mutu ringkasan dan typo, riwayat Q&A, ekspor JSON, diarization.

### Status P0 setelah merge 55 dan 56

- GitHub [#52](https://github.com/mirzasnowy/recaps/pull/52) adalah draft dengan head `25b80c92405536a55aaf7aa78258f681e8ccab45`. [#55](https://github.com/mirzasnowy/recaps/pull/55) squash merge sebagai `b46236f` dan [#56](https://github.com/mirzasnowy/recaps/pull/56) sebagai `25b80c9`, keduanya ke cabang kandidat. [Head uji gabungan](https://github.com/mirzasnowy/recaps/actions/runs/52136165447) `c65f8c1` lulus 6/6 dan tree-nya identik dengan squash terakhir. Status CI #52 dicatat pada check run #52 untuk head itu. Main `5d16445` dan PR #21 tetap di luar merge ini.
- Saat uji gabungan pertama, origin E5 privat persisten memakai `876a7ef`. Lab gabungan E5 menguji TLS privat, verifikasi sertifikat STARTTLS OCI, audio manusia 22 detik yang putus dan menyimpan dua segmen dengan satu event finalisasi, serta batch bertanda tangan yang menghasilkan delapan segmen. Akun lain ditolak dan hapus lewat API menghapus objek berretensi. Container dan volume lab dibuang serta aturan NSG kembali persis. Pada satu putaran, readiness WebSocket 0,492 detik, final pertama dari frame pertama 23,295 detik, dan frame terakhir hingga selesai 8,354 detik. Bukti ini mencakup satu putaran, tanpa p95 atau klaim kapasitas.
- SMTP aplikasi #55 memakai verifikasi sertifikat. Lab OCI mengirim tepat satu verifikasi akun dan satu reset. Pemilik mengonfirmasi dua email di inbox, token dipakai sekali dan kata sandi lama ditolak setelah reset. Uji gabungan hanya mengulang handshake. Bukti inbox Grafana dan bukti empat detektor tetap tercatat terpisah di bawah. SMTP Grafana pada origin persisten masih mati.
- Rollback terisolasi `876a7ef` ke `f771040` pada skema `0007_transcript_changes` memulihkan dua DB uji dari dump 57.041 byte dengan inventaris tabel cocok. API, stream, worker dan web dialihkan. Image lama sehat dalam 16 detik, kandidat kembali sehat dalam 13 detik. Guard menolak skema main `0001_initial`. Image lama diturunkan dari image kandidat dengan delta API yang diperiksa. Web punya sumber identik. Tidak ada downgrade migrasi atau perpindahan origin persisten.
- Satu sesi live 22 detik dan satu batch 90 detik pada `876a7ef` benar-benar overlap 22,05 detik, menghasilkan dua dan delapan segmen. Minimum RAM tersedia 5.888 MiB dari sepuluh sampel. Pengujian sendiri sebelumnya memicu satu log gagal palsu saat socket putus, yang diperbaiki #56. Error browser dari request uji memberi HTTP 204, counter naik satu dan request ID cocok di Loki privat melalui empat field yang diizinkan. Ingress metrik menjawab 404. Label rilis serta notifikasi error aplikasi belum terbukti.
- Cost API terakhir yang tercatat untuk kompartemen Recaps bernilai SGD 1,908495 sampai batas hari UTC lengkap. Angka SGD 41 berasal dari receipt latihan detektor dengan ambang SGD 40. Saldo kredit terkini dan biaya sesi ini tidak diatribusikan dari angka tersebut.

### Recovery dependensi dan kapasitas terbatas

28 Desember 2026 WIB. [#52](https://github.com/mirzasnowy/recaps/pull/52) masih draft di `25b80c9` dengan CI 9/9. Tree memuat squash #55 `b46236f` dan #56 `25b80c9`. Dua lab memakai image aplikasi yang dibentuk dari runtime terverifikasi dan delta sumber tepat pada head kandidat.

- Lab recovery menghentikan PostgreSQL dan Redis bergantian. Readiness melalui TLS privat masing-masing bergerak HTTP 200 ke 503 lalu kembali ke 200. PostgreSQL terdeteksi setelah 0 detik bulat dan pulih dalam 2 detik. Redis terdeteksi dalam 9 detik dan pulih dalam 0 detik bulat. Angka pembulatan mengikuti interval pengamatan harness.
- Saat worker berhenti, unggahan audio manusia bertanda tangan tetap antre di Redis. Worker yang dihidupkan memproses job yang sama menjadi delapan segmen. Akun lain ditolak dan hapus lewat aplikasi menghapus objek audio yang masih disimpan.
- Lab kapasitas memproses satu live dengan audio 22 detik bersama dua batch 90 detik. Live menyimpan dua segmen dan setiap batch delapan. Overlap terukur 23,017 detik terhadap penerimaan frame live dan umpan status batch. WebSocket siap 0,525 detik, final pertama 25,548 detik dari frame pertama dan status selesai 17,522 detik setelah frame terakhir. Kedua batch selesai 37,09 detik dari awal frame live.
- RAM host tersedia minimum 5.971,9 MiB dari sembilan sampel. API mencapai 1.026,05 MiB dengan satu worker API. Gunakan batas memori yang diuji di lab bila membawa konfigurasi ini ke staging. Satu putaran tidak menetapkan p95, WER, jumlah pengguna atau kapasitas multi-live. Kedua lab bersih dan aturan NSG kembali persis.
- Promosi privat dari `876a7ef` ke `25b80c9` memakai kedua image yang telah diuji. Preflight memeriksa digest, skema `0007_transcript_changes`, antrean kosong, receipt backup segar dan timer operasional. API, stream, worker, web dan TLS privat sehat setelah promosi. Skema dan volume tetap dipakai. Operator mengembalikan seluruh aturan NSG sementara. Ingress web publik masih tertutup.
- Lab jalur staging menguji Caddy dan MinIO melalui origin TLS privat yang sama. PUT bertanda tangan diterima, percobaan overwrite menerima 412, GET bertanda tangan mengembalikan byte yang sama, GET tanpa tanda tangan menerima 403, endpoint admin menerima 404 dan hapus lewat aplikasi kembali 404 dari storage. WebSocket putus tetap menyimpan dua segmen dan batch menyimpan delapan segmen. Jalur ini memakai CA lab.
- OCI masih mencatat satu E5 RUNNING dan dua bucket cadangan dengan akses privat dalam kompartemen Recaps. Biaya Recaps SGD 1,908495 sampai batas lengkap terakhir yang dikembalikan API. Saldo kredit sekarang belum terverifikasi.

### Staging publik kandidat 52

28 Desember 2026 WIB. Luna memasang DNS web untuk apex dan www. Entri NSG `recaps-stage52-web-80` dan `recaps-stage52-web-443` membuka hanya TCP 80/443 untuk Caddy. Aturan SSH sementara ditutup. Sertifikat publik valid di kedua hostname. HTTP pada keduanya dan HTTPS pada www mengarah ke apex dengan 308. Laptop dan host Tencent masing-masing membuktikan HTTPS apex dan readiness HTTP 200. Laptop juga membuktikan login, health dan opsi akun HTTP 200 serta metrik dan admin storage HTTP 404. Pendaftaran publik dan billing live mati.

Origin staging memakai kandidat `25b80c9` dengan jaringan storage internal dan jalur objek bertanda tangan melalui Caddy. Readiness privat, stream dan heartbeat worker aktif lolos sesudah perubahan. Dua percobaan awal kembali ke halaman maintenance karena konflik alokasi jaringan saat recreate paralel, kemudian pemeriksaan jumlah worker yang terlalu ketat. Pemasangan berurutan dan verifikasi heartbeat worker dari container aktif menyelesaikan keduanya. Pengujian publik mencakup permukaan web dan readiness. Uji login berakun, pengolahan audio nyata dan relay email dilacak sesuai lingkungan bukti masing-masing.

Pemilik meminta merge paket yang sama ke main setelah staging stabil dan feedback positif. Main masih `5d16445`. Lanjutkan uji alur berakun, pemantauan dan feedback sendiri di [issue #22](https://github.com/mirzasnowy/recaps/issues/22).

### Preflight butir 30

27 Desember 2026. Saat preflight, kandidat #52 memakai `876a7ef` dengan CI 9/9. Arsip pemindaian cocok byte demi byte dengan Git dan SHA-256 `67a6b8819f986d9650fd3fbe8a1371af6544dcaf3708978e29e988e2c0df57c3`. Gitleaks 8.30.0 menemukan satu fixture kata sandi yang sengaja ditolak dalam `test_auth.py`, tanpa temuan lain. Arsip sumber runner `3b6e62b1672fb7f1258cfc5189a41f2025b40a20942eea175b9f52b7d73bd41c` lolos verifikasi bundel.

Validasi Bash, Python, browser runner dan Compose lokal lulus. Manifest QA mengunci tag kandidat, jaringan data internal, tanpa port aplikasi yang dipublikasikan. Grafana dan Loki hanya mengikat loopback dan SMTP QA mati. Perbaikan runner privat mencakup argumen shell, guard restore terhadap ID image yang berjalan, timer pembersih dan latihan rollback API ke image kompatibel. Langkah tersebut masih perlu dijalankan di target.

Satu snapshot console OCI berisi fingerprint ED25519 dengan satu kunci yang cocok. Aturan saat dicek memuat satu SSH /32 dan subnet tanpa ingress. Tidak ada SSH, perubahan aturan, atau sesi QA baru. Cost API menampilkan SGD 2,576 untuk seri Compute bulanan. Estimasi lama untuk 40 menit sebesar SGD 0,078 masih perlu dicocokkan dengan kredit yang tersedia. Layanan yang tercatat melaporkan saldo tersedia 0 dan kueri commitment tidak memberi bukti kredit tambahan. Satu E5 tercatat RUNNING dan tidak ada instance Always Free aktif di kompartemen Recaps. Izin awal selanjutnya dipakai setelah konfirmasi pemilik. Lihat hasil sesi privat di bawah.

Saat preflight, dua resolver publik mengembalikan SERVFAIL untuk apex, www dan CNAME DKIM. Snapshot saat itu memuat 31/51 dan butir 30 belum lulus. Hasil terbaru DNS email, monitoring dan notifikasi ada di [bukti kandidat](#biaya-dan-probe-mandiri-kandidat).

### E5 privat 876a7ef

Pemilik mengonfirmasi saldo trial melalui OCI Console. Kandidat yang sama dibangun di E5 amd64 setelah fingerprint ED25519 cocok dan SSH sementara /32 dipasang. Digest API `sha256:be905a2eb79c48e8e3bc622f9133256ebdd996dc460f91caf0a72f8bdcd85c7a`, web `sha256:27176e3a9862533607ddd1ae8c367bca6d4a36a97f7ab4f77fe0305ec76da9f7`.

Edge, TLS privat, PostgreSQL, Redis/RQ dan MinIO lulus alur login, pendaftaran tertutup, billing mati, unggah bertanda tangan, anonimitas objek, isolasi dua akun, tugas persisten, ekspor serta Q&A dengan sitasi. Whisper memproses audio manusia Indonesia 90 detik menjadi delapan segmen; ringkasan memakai fallback ekstraktif. Monitoring sementara berjalan dua siklus. Prometheus mengambil metrik, Grafana memuat tujuh aturan dan Loki menemukan request ID nyata dengan empat field yang diizinkan.

Sesi pertama berhenti pada prasyarat objek audio dalam backup. Akun QA memakai retensi 0 hari dan langkah setelah transkripsi menghapus rekaman sesuai kebijakan. Fixture pengulangan mempertahankan audio tujuh hari hanya pada akun pengujian restore. Hapus dan rollback belum dibuktikan pada sesi pertama. Pembersihan membuktikan nol container, jaringan dan volume QA, lalu aturan NSG cocok byte demi byte dengan snapshot awal. Cost API menampilkan seri Compute SGD 2,576 sebelum dan SGD 2,837 sesudah. Ini agregat bulanan dan bukan biaya yang diatribusikan ke sesi.

Sesi kedua menguji SHA yang sama dengan retensi audio fixture tujuh hari. Digest API `sha256:0583d2438873186372c13b1f1488126238fd95a18734af70c507fdeab9a8eb50` dan web `sha256:9cf151e756d7ea70ca41b46fbefa9311c3c4c29a6912ce49635080c0d1255f6e`. Origin dan TLS privat kembali sehat. Backup E5 tersegel di luar host dan dapat dibaca ulang. Dump PostgreSQL berukuran 61.711 byte dan audio 2.880.078 byte cocok dengan checksum sampel. Bukti restore penuh, hapus dan rollback dari sesi kedua belum dapat disimpulkan setelah tool terputus. Aturan awal NSG dipulihkan pada 17.55.46 WIB. Cost API Compute tetap SGD 2,837 pada pembacaan berikutnya.

Luna memperbaiki delegasi dengan Cloudflare. Google dan Cloudflare menjawab NS/SOA yang sama. Apex dan www belum memiliki A, dan pengujian CNAME/TXT DKIM, SPF serta DMARC belum menemukan record. Rilis web dan pengiriman Grafana tetap menunggu. Belum ada monitoring permanen, TLS publik, undangan atau bukti penutupan butir 30 dari kedua sesi sementara.

### Readback monitoring E5 dan Tencent

27 Desember 2026 WIB. Kandidat privat `876a7ef` dibaca dengan host key ED25519 yang dipin dari OCI Console. Interval 18.22.19 hingga 19.40.07 WIB mencakup masa setelah SSH operator pertama ditutup dan sebelum koneksi readback. Timer `recaps-876-private-observe.timer` enabled dan active. Journal mencatat 212 koleksi sukses dan Prometheus menyimpan 154 timestamp koleksi berbeda dalam interval tersebut. Sampel kolektor termutakhir di journal pukul 19.39.50 WIB. Aturan SSH sementara satu IP dihapus dan semua aturan NSG awal cocok pada pembacaan akhir.

Pada readback 19.40 WIB, kedua receipt belum tersedia dan listener Tencent ke kandidat belum terpasang. Journal Tencent mencatat empat eksekusi probe antara 19.33 dan 19.39 WIB. [Konfigurasi berikutnya](#biaya-dan-probe-mandiri-kandidat) membuktikan kesiapan jalur mandiri dan receipt. Ketahanan sesudah reboot tetap berada di luar latihan ini.

### Biaya dan probe mandiri kandidat

27 Desember 2026 WIB. Google dan Cloudflare mengembalikan DKIM, SPF dan DMARC yang dipublikasikan Luna. OCI Email Delivery mengonfirmasi domain dan selector DKIM aktif. Latihan Grafana di E5 memakai empat rule kandidat dengan webhook lokal. Hasilnya tepat satu firing dan satu resolved. Setiap payload memuat disk, antrean, usia backup dan biaya. Setelah itu, pemilik mengonfirmasi dua pesan di inbox operator, masing-masing memuat keempat sinyal. Bukti ini berlaku untuk jalur notifikasi. Stack latihan dibersihkan dan semua rule NSG awal dipulihkan persis.

Probe Tencent ke E5 memakai reverse SSH antarmesin, listener loopback dan CA privat yang dipin. Timer `recaps-e5-private-probe.timer` aktif. Pada 20.00.16 WIB readiness sehat, pada 20.00.17 WIB probe mendeteksi putus ketika tunnel dihentikan, lalu sehat kembali pukul 20.00.20 WIB setelah tunnel dipulihkan. Timer juga mencatat sampel sehat pukul 20.01.21 dan 20.02.22 WIB. Latihan menghentikan tunnel tersendiri dan membiarkan stack kandidat berjalan.

Dynamic group OCI `recaps-e5-cost-read` cocok dengan tepat satu instance E5. Policy `recaps-e5-cost-read-usage` berisi satu pernyataan `Allow dynamic-group recaps-e5-cost-read to read usage-report in tenancy`. API Usage menerima filter kompartemen Recaps pada setiap kueri. Job memakai instance principal, mengambil data SGD untuk hari UTC lengkap di bulan berjalan, dan hanya menulis receipt berisi total, cap, periode dan waktu pembacaan. Akses IMDS dari jaringan container Docker diblokir oleh `recaps-e5-imds-guard.service`.

`recaps-e5-cost.timer` aktif. Eksekusi pertama yang terverifikasi dan eksekusi timer pukul 20.30.06 WIB membaca dua baris biaya Recaps dengan total SGD 1,908495258944 sampai 27 Desember pukul 00.00 UTC. Receipt kedua terbit pukul 20.30.07 WIB. Collector membaca nilai itu dengan cap SGD 50 dan ambang alarm SGD 40. Pembacaan periode lengkap tersebut belum mencakup biaya pada sisa hari UTC berjalan.

Untuk mencabut akses biaya, hentikan dan nonaktifkan `recaps-e5-cost.timer` lalu hentikan `recaps-e5-cost.service`. Di IAM OCI, cabut policy `recaps-e5-cost-read-usage` terlebih dahulu dan hapus dynamic group `recaps-e5-cost-read` setelah konfirmasi operator. Verifikasi akses Usage API E5 sudah ditolak melalui uji autentikasi yang terlingkup. Receipt lama akan dianggap basi oleh kolektor sesuai ambang alert.

### Pemulihan kandidat dari arsip privat

Arsip E5 kandidat `876a7ef` yang tersegel sebelumnya dibuka di laptop operator. Dump SQL 61.711 byte dipulihkan ke PostgreSQL 16.16 terisolasi di Tencent. Versi Alembic `0007_transcript_changes`, digest isi 23 tabel, dua pengguna uji dan relasi pemilik satu rapat cocok. Latihan SQL selesai dalam 7,97 detik dan container pemulihan sudah dibuang. Rekaman uji 2.880.078 byte juga dipulihkan ke object store terisolasi di E5. Tipe MIME dan SHA-256 cocok, pemeriksaan setelah hapus mengembalikan 404, dan resource pemulihan dibersihkan. Latihan objek belum menguji penghapusan melalui UI atau API aplikasi.

### Backup dua target kandidat

Database E5 `876a7ef` dienkripsi dengan age sebelum unggah. Bucket OCI yang sudah ada memakai prefix khusus E5 dan user API terpisah. Policy `recaps-e5-backup-objects` membatasi izin pada `OBJECT_CREATE`, `OBJECT_INSPECT` dan `OBJECT_READ` untuk prefix tersebut. Penandatangan backup berbeda dari instance principal biaya. Target kedua memakai SFTP dengan akun dan chroot tersendiri di Tencent. Kedua tujuan melewati baca ulang ciphertext dan checksum sebelum receipt `last-success` diterbitkan.

Salinan OCI dan Tencent masing-masing ditarik kembali, didekripsi di laptop dan dipulihkan ke PostgreSQL 16.16 terisolasi di Tencent. Kunci pemulihan berada di laptop operator. Kedua restore menghasilkan digest isi 23 tabel yang sama pada revisi `0007_transcript_changes` dan tidak memiliki rapat tanpa pemilik. Waktu latihan restore database 5,09 detik dari OCI dan 5,06 detik dari Tencent, dihitung setelah dekripsi. Eksekusi yang dijadwalkan systemd secara terpisah menerbitkan receipt kedua. Timer harian `recaps-e5-offsite-backup.timer` aktif pada 02.30 WIB.

Untuk mencabut akses backup, hentikan timer dan service `recaps-e5-offsite-backup`. Cabut policy `recaps-e5-backup-objects` dan kunci API user backup di OCI. Cabut kunci akun SFTP `recaps-e5-backup` di Tencent. Lakukan pencabutan setelah operator mengonfirmasi jadwal penggantinya dan akses pemulihan untuk salinan yang dipertahankan.

### Uji terpisah keempat detektor

27 Desember 2026 WIB, kandidat `876a7ef` di E5. Kolektor kandidat membaca volume ext4 uji khusus, Redis dan RQ uji dari image API kandidat, serta dua receipt latihan. Prometheus mengambil output kolektor. Grafana memakai ekspresi, interval evaluasi 30 detik dan masa pending dua menit dari kandidat. Rute webhook uji mengelompokkan per nama alert dengan interval notifikasi singkat. Setiap putaran mengubah satu input. SMTP latihan ini mati, karena jalur email sudah dibuktikan dengan konfirmasi inbox terpisah.

| Detektor | Nilai dari kolektor | Firing WIB | Resolved WIB |
| --- | --- | --- | --- |
| Disk | 6.232.285.184 byte turun ke 674.828.288 byte setelah volume uji diisi, lalu kembali ke 6.232.285.184 byte | 20.17.26 | 20.18.27 |
| Antrean | 0, enam job RQ sungguhan di antrean `default` dalam Redis uji, lalu kembali ke nol | 20.21.28 | 20.22.28 |
| Backup | Receipt uji berubah dari segar menjadi 28 jam dan kembali segar | 20.25.25 | 20.26.24 |
| Biaya | Receipt uji bergerak dari SGD 3 ke SGD 41 dengan cap SGD 50, lalu kembali ke SGD 3. SGD 41 digunakan sebagai input latihan. | 20.29.27 | 20.30.28 |

Grafana mengirim tepat delapan transisi ke webhook lokal, satu firing dan satu resolved untuk masing-masing rule. Readback sesudah latihan mengonfirmasi container dan volume uji sudah bersih, aturan NSG awal dipulihkan persis, serta `/readyz` dan `/login` mengembalikan HTTP 200 melalui TLS privat. Kolektor membaca kedua receipt operasional. Inbox privat Tencent menyimpan pasangan origin alarm dan recovered pukul 20.00.17 dan 20.00.20 WIB. Status Tencent masih operational pada 20.32.14 WIB. Kueri publik pada 20.30 WIB belum menemukan A atau AAAA untuk apex maupun www.

### Monitoring persisten privat E5

27 Desember 2026 WIB. Pemilik mengizinkan pemasangan privat yang tetap berjalan setelah akses operator ditutup. Staging memakai kandidat beku `876a7ef` dan kedua ID image sesi E5 kedua. Pemeriksaan instalasi membuktikan TLS dan readiness privat, PostgreSQL/Redis sehat serta API/stream/worker sehat. S3-compatible storage staging memakai volume privat dan akses terbatas pada bucket. Registrasi bebas dan billing mati. Tidak ada port aplikasi yang dipublikasikan. Grafana dan Loki terikat loopback. SMTP Grafana dinonaktifkan pada stack persisten.

Timer `recaps-876-private-observe.timer` enabled dan active. Dua koleksi berbeda, scrape Prometheus, tujuh aturan Grafana serta lookup request ID API asli dengan field yang diizinkan di Loki terbukti. Aturan NSG awal dipulihkan dan koneksi operator ditutup pada 18.22.19 WIB. [Readback pasca-SSH](#readback-monitoring-e5-dan-tencent) kemudian membuktikan koleksi mandiri. Reboot tidak termasuk latihan.

Autentikasi OCI SMTP lewat STARTTLS dan penerimaan envelope lulus ulang. Kuota OCI 200 per hari dan laju 10 per menit. Tidak ada DATA, alarm atau pemulihan dikirim dalam pengecekan. Delegasi Cloudflare sudah terlihat di Google serta Cloudflare. Record A web sengaja ditahan sesuai arahan pemilik. DKIM, SPF dan DMARC serta pengiriman sebenarnya masih perlu verifikasi. Izin inbox mencakup tepat satu pasangan uji dan harus mencakup kondisi yang diklaim. Kebijakan bawaan Grafana mengelompokkan berdasarkan nama alert. Uji grouping di penerima lokal sebelum relay diaktifkan, atau mintakan izin volume yang sesuai.

Setelah monitoring ditutup, P0 berlanjut ke [bukti terbaru](#staging-publik-kandidat-52).

### Kandidat closed beta dan monitoring

[Draft #52](https://github.com/mirzasnowy/recaps/pull/52) memakai `876a7ef68916d09c1c0f921f096ec683fd216979` dengan CI 9/9 sebelum [batch #55 dan #56](#status-p0-setelah-merge-55-dan-56). Kandidat memuat #21, #23–26, #43 hingga `5077370`, #45, #46, #48–51, #53 dan #54. #53 dan #54 masing-masing lulus 6/6 dan telah digabung ke cabang kandidat. Main tetap `5d16445`. #21 dan #52 tetap terbuka. #44 dan #47 berada di luar cakupan kandidat.

- [#53](https://github.com/mirzasnowy/recaps/pull/53) `0c113c4` mematok Sharp dan tar yang sudah dipatch sambil mempertahankan runtime Whisper yang ada. Audit npm dari tiga entri high turun menjadi nol. Upgrade Transformers.js 4 di head terdahulu lulus build dan gagal pada uji Whisper offline. Perubahan runtime itu sudah ditarik dari diff terkini. Head `085c16f` gagal instalasi Linux karena pengunduh CUDA opsional memakai API stream tar lama. Head terbaru melewati pengunduh CUDA, yang tidak dipakai browser. Build dan typecheck Windows lulus untuk patch dependensi. CI head terbaru serta uji Chromium offline dengan audio manusia menentukan kesiapan integrasi. Pemeriksaan OSV pada 93 paket Python dari lockfile kandidat awal tidak mengembalikan advisori. Gitleaks pada arsip kandidat awal menandai satu nilai yang dipakai sebagai kata sandi salah dalam tes rate limit. Tinjauan baris memastikan nilainya adalah fixture tes.
- [#54](https://github.com/mirzasnowy/recaps/pull/54) `a98045f` menambahkan Prometheus, Loki, Grafana dan tujuh aturan alarm. Docker lokal membuktikan health, scrape exporter, provisioning dashboard dan alert, bind loopback, serta request API nyata yang ditemukan di Loki melalui Grafana. Log audit berisi empat bidang operasional yang diizinkan. Tes regresi membuktikan filter kode kontrol ANSI dan field log. Pengoperasian di E5, timer tanpa laptop, sumber biaya periodik, alarm dan pemulihan ke inbox masih memerlukan bukti target.
- Edge lokal menjalankan Whisper 3.8.1 dari cache dengan browser offline. Rekaman manusia Indonesia 90 detik menghasilkan delapan segmen dalam 56,79 detik. Hasil satu rekaman ini membuktikan jalur offline dan belum mengukur WER. PostgreSQL 16.13 lokal membuktikan migrasi bersih dan upgrade dari main `0001_initial` ke `0007_transcript_changes` dengan satu akun QA tetap utuh. Konfigurasi Caddy untuk kedua domain lulus validasi offline dengan jaringan kontainer dimatikan.
- OCI Email Delivery Singapore sudah memiliki satu approved sender dan satu identitas SMTP khusus Grafana dengan izin hanya memakai approved sender di kompartemen Recaps. Kredensial disimpan privat di laptop. OCI menerima autentikasi STARTTLS dan alamat envelope, lalu transaksi dibatalkan sebelum DATA. Kuota trial yang dikembalikan API adalah 200 email per hari dan 10 per menit. Domain email aktif, DKIM menunggu publikasi DNS oleh Luna. Kedua pesan uji Grafana belum dikirim. Dua pesan OCI Notifications pada sesi privat terdahulu tetap tercatat sebagai bukti jalur origin.
- Pemilik memberi izin satu sesi privat di E5 yang sama khusus untuk `876a7ef`, batas SGD 1 dari kredit trial, verifikasi fingerprint sebelum SSH, akses sementara satu IP jika diperlukan, dan wajib teardown serta pulihkan aturan akses. Izin ini kemudian dipakai. Lihat [hasil dan digest kedua sesi](#e5-privat-876a7ef).
- Kueri DNS dari sesi ini tidak berhasil me-resolve A untuk `recaps.id` dan `www.recaps.id`. **Setelah butir 30 dan gerbang rilis P0 terbukti, tujuannya adalah closed beta live di kedua nama itu.** Situs harus dapat diakses dari internet melalui TLS valid. Akun tetap terbatas untuk undangan dan billing live tetap mati. Jalankan smoke publik, mulai dari 3–5 pengguna, lalu gabungkan SHA rilis dan beri tag sesuai persetujuan.

### Butir 28 pemulihan luar host

[#49](https://github.com/mirzasnowy/recaps/pull/49) `c2b9d67` di atas [#48](https://github.com/mirzasnowy/recaps/pull/48) `8054747` menambah pemulihan dari satu arsip eksplisit. Skrip memverifikasi checksum ciphertext, autentikasi age dan katalog dump sebelum menulis ke PostgreSQL. Target adalah DB kosong terisolasi dengan nama `recaps_restore_*` dan pemilik dari lingkungan pemulihan. Restore berjalan dalam satu transaksi. Profil baca dan identitas pemulihan disimpan di luar origin.

Docker Linux tanpa jaringan menjalankan PostgreSQL 16, age dan rclone nyata dengan dua tujuan lokal. Tiap restore memulihkan 501 baris, relasi pemilik dan isi yang sama dengan snapshot. Peran pemulihan memiliki tabel. Baris ke-502 ditulis setelah backup dan tidak ikut dipulihkan. Waktu unduh sampai DB pulih adalah 248 ms dan 201 ms. Ini pengukuran lab sebelum smoke aplikasi. Tujuh kasus penolakan mencakup tujuan aktif, nama arsip keliru, DB berisi data, checksum hilang, ciphertext rusak, nama di checksum keliru dan identitas age salah. Uji kegagalan upload kedua mempertahankan tanda sukses lama dan tidak menerbitkan checksum baru.

**Latihan terjadwal lulus pada 27 Desember 2026 WIB.** [#50](https://github.com/mirzasnowy/recaps/pull/50) `596a68d` memakai mode upload-only. PostgreSQL 16.16 di E5 memakai skema `0007_transcript_changes` dan 501 segmen QA. Timer kedua memicu unit pukul 08.13.37 WIB dan keluar 0 sekitar dua detik kemudian. Timer pertama berhenti pada systemd 243/CREDENTIALS sebelum menjalankan skrip. Siklus yang lulus memakai direktori kredensial root-only di RAM. Timer berulang dan `LoadCredential` pada layanan permanen masih perlu validasi.

- Bucket OCI QA privat berversi memakai instance principal terikat pada E5 dengan izin metadata dan pembuatan objek yang dibatasi bucket. Tencent memakai chroot SFTP QA, dengan writer dari E5 saja. Kedua writer dapat list dan upload. Keduanya ditolak saat membaca isi. Reader Tencent ditolak saat menulis. Dua izin baca per objek OCI dicabut setelah unduh. Kunci privat age berada di laptop di luar repo.
- Dua ciphertext 63.631 byte dan checksum cocok dengan receipt yang dibaca melalui SSH E5. Pengujian dengan kunci age salah tidak menulis tabel. Masing-masing salinan dipulihkan ke DB terpisah di laptop. Isi 30 tabel dan sequence serta relasi pemilik cocok. Smoke API terisolasi lulus untuk login, transkrip, ringkasan dan ekspor akun. Pembacaan OCI pertama gagal di transport, lalu berhasil di endpoint resmi Singapore dengan arsip yang sama.
- RTO QA dari mulai unduh sampai smoke API 11,246 detik untuk OCI dan 10,142 detik untuk Tencent. Titik tulis terakhir yang kembali berjarak 281,197 detik dari insiden QA, dengan satu segmen pascasnapshot yang sengaja tidak terpulihkan. Ukuran ini berlaku untuk fixture dan host pemulihan yang sudah disiapkan. Pengujian belum menetapkan SLA produksi.
- Timer dan stack QA berhenti. Nol kontainer, network, atau volume proyek tersisa. Folder RAM dibersihkan dan aturan NSG kembali identik pukul 08.17.44 WIB. Salinan terenkripsi tetap tersedia. Laju Compute indikatif SGD 0,116 per jam. Jendela SSH sekitar 21 menit memberi perkiraan Compute SGD 0,042. Cost API tetap melaporkan Compute bulan berjalan SGD 1,705355958944 dan nol untuk Block Storage serta Object Storage. Saldo promosi dan biaya akhir siklus belum dikonfirmasi API. Izin biaya uji SGD 1.

Butir 28 lulus untuk satu siklus terjadwal. Bukti gangguan origin pada butir 30 dicatat di bawah.

### Butir 30 alarm origin privat

[#51](https://github.com/mirzasnowy/recaps/pull/51) `48f588c` menambah probe TLS yang hanya mengakses loopback. Tes lokal memeriksa sehat, 503, pulih, mismatch nama TLS dan penolakan input publik. Origin kandidat E5 memakai image API privat yang sama dengan uji #45, model E5 dan Whisper hanya-baca, PostgreSQL skema 0007, Redis, storage privat, Caddy dan Postfix internal. Gateway terikat ke loopback. Probe Tencent memeriksa `/readyz` lewat dua forward SSH loopback yang dijembatani laptop operator, dengan CA khusus sesi. DNS dan pemantau produksi tetap pada kondisi awal.

Probe melihat readiness sehat, melihat gangguan setelah API QA dihentikan, lalu melihat sehat setelah API dinyalakan. OCI Notifications menerima tepat satu ALARM origin sekitar 08.33.48 WIB dan satu RECOVERED origin sekitar 08.34.24 WIB, keduanya HTTP 202. Pemilik mengonfirmasi dua pesan diterima di inbox. Audit mencatat dua percobaan dan dua penerimaan. Tidak ada pengulangan pesan TEST. Kedua forward berhenti, stack QA dibersihkan dan aturan NSG kembali identik pada 08.35.30 WIB.

Cakupan ini membuktikan alarm origin menuju inbox di jalur privat. Probe permanen Tencent tetap maintenance. Cakupan jenis alarm lain, Grafana ke email, inspeksi log request ID, dan probe yang tidak bergantung pada jembatan operator masih terbuka. Checklist tetap 31 dari 51.

### Bukti uji per lingkungan

- E5 privat, 26 Desember. Docker 29.1.3, Compose 2.40.3 dan Buildx 0.30.1. Checksum arsip sumber `45c9f0e` cocok. Build API dan web amd64, web 200 serta health API dan stream 200. Pengujian health memakai TestClient dengan konfigurasi dev. Pemeriksaan baru tetap perlu mencocokkan identitas host.
- Uji gabungan terdahulu memakai tree lokal `008cb6d` dari #23–26. Dua mount model hanya-baca dengan UID 10001, SQLite dan mode dev. Kueri dan 17 dokumen menghasilkan vektor satuan 384 dimensi. Whisper Small int8 memproses satu klip sintetis 4,335 detik dalam 2,654 dan 1,762 detik. Pendaftaran email ditolak 403. Hasil CI di bawah berlaku per PR. Tree lokal itu belum menjadi satu rilis.
- [Regresi RAG](../../apps/api/tests/test_rag_benchmark.py) pada `287a8b9` mengulang tiga tes Windows dengan SQLite, hashing-384, 42 soal sintetis dan jawaban ekstraktif. Hit@6 95,83%, kutipan valid literal 25/27 (92,59%), penolakan benar 100% dan recall klaim 91,67%. Dua celah tersisa pada jawaban parsial dan angka. Belum ada penilai semantik independen.
- [#33](https://github.com/mirzasnowy/recaps/issues/33) dan [#34](https://github.com/mirzasnowy/recaps/issues/34) ditutup sesuai cakupan latihan. [#42](https://github.com/mirzasnowy/recaps/pull/42) menguji enam rekaman Google FLEURS lokal. Pada regresi tujuh teks sintetis `e9de4ef`, dua dari enam usulan salah. Penerimaan pengguna, koreksi semantik dan konflik antarperangkat fisik masih terbuka.

## Rekonsiliasi 27 Desember 2026

**Butir 24 lulus dalam sesi privat. Akses pengguna masih ditahan.** [#22](https://github.com/mirzasnowy/recaps/issues/22) memakai satu E5 Flex di Singapore, 2 OCPU, RAM 12 GB dan boot 80 GB. Timeout awal teratasi dengan verifikasi identitas melalui OCI dan satu aturan SSH /32 sementara khusus operator. Stack uji sudah dihentikan. VM tetap aktif. Jangan memakai ulang izin atau data sesi yang sudah ditutup.

Pemakaian Desember yang dilaporkan OCI hingga 26 Desember UTC mencapai 27,3825 OCPU-jam dan 164,2956 GB-jam. Compute SGD 1,589276358944, Block Storage dan Object Storage SGD 0. Angka merupakan biaya terlapor bulan berjalan, termasuk penggunaan sebelum sesi. CREDIT harian dan bulanan kosong. ALLCREDIT yang sebelumnya kosong mengembalikan 429 pada pemeriksaan ulang. API langganan dan ledger masing-masing mengembalikan 401 dan 404. Saldo promosi belum diketahui. Pada audit awal kedua bucket privat memakai versioning. Metadata state menunjukkan 51 versi, 207.547 byte, dua objek aktif. Backup memuat satu versi 2.513 byte. Isi belum diuji ulang. Trial aktif sampai 24 Januari 2027 pukul 06.59.59 WIB. Targetkan migrasi dan pemulihan sebelum tenggat E5 dan boot pada 20 Januari pukul 12.00 WIB. Penghapusan memerlukan izin.

[PR #43](https://github.com/mirzasnowy/recaps/pull/43) berbasis #41 `1e39eea`. [Hasil CI](https://github.com/mirzasnowy/recaps/pull/43/checks) harus cocok dengan head GitHub. [Workflow #44](https://github.com/mirzasnowy/recaps/pull/44) `0d224a5` berbasis main `5d16445` lulus 7/7. Pemeriksa baca-saja mencocokkan isi checklist lokal dan remote pada `39cd99b` serta membaca ulang kelima bagian Mem0. Main belum memiliki checklist. Penghapusan branch otomatis dan CD main menahan merge.

### Sesi privat #22 pada 27 Desember

Sumber aplikasi di atas #21 `efdcefa` memakai #23 `046b45d`, #24 `6326eec`, #25 `43a13a3` dan #26 `78c8d6d`. Arsip 209 berkas cocok di kedua sisi, awalan SHA-256 `b5296e29f261ed4b`. Konfigurasi awal gagal karena stream mengambil alamat tetap Caddy, inferensi ONNX melampaui 1 GiB dan direktori sumber web 0700 menolak akses font. [#45](https://github.com/mirzasnowy/recaps/pull/45) `2e957ac` memisahkan alokasi alamat dan memakai satu proses API dengan batas 3 GiB pada overlay privat. Web dibangun ulang dengan izin direktori yang sesuai. [CI #45](https://github.com/mirzasnowy/recaps/actions/runs/51997704725) lulus 6/6. Gabungan itu diuji di E5 amd64 dan belum masuk ke #21 atau main.

- **Akses dan layanan.** Kunci ED25519 dipastikan lewat konsol OCI sebelum SSH. Tunnel loopback, TLS 1.3 internal dan nol port host terpublikasi. Sembilan layanan berjalan dengan enam mount model hanya-baca. PostgreSQL 16.16 bermigrasi ke 0007. Redis, RQ, Caddy, web, API, stream, MinIO serta Postfix internal dengan STARTTLS diuji. Readiness produksi 200 tiga kali, respons pertama 13,11 detik. Puncak memori API saat itu 1.978.728.448 byte, tanpa OOM baru. Health API dan stream 200. Metrik melalui gateway 404 dan akses langsung anonim 403.
- **Akun dan privasi.** Di Edge, formulir dan tautan daftar tertutup. API menolak dengan 403 tanpa cookie. Dua akun uji dan dua meter tetap sama, tanpa sesi, token email, persetujuan atau pengiriman email baru. Login memberi cookie Secure, HttpOnly, SameSite=Lax dan `/me` 200. Checkout ditolak sebelum provider. Akun kedua menerima 404 untuk rapat, teks dan ringkasan. Catatan teks Mode Privat ditemukan di IndexedDB tanpa permintaan tulis atau WebSocket selama pengamatan. Audio Privat dan dua perangkat fisik belum diuji.
- **Unggah dan hasil.** Satu WAV manusia berbahasa Indonesia berdurasi 90 detik. URL bertanda tangan 200, PUT bersyarat 200, konfirmasi 202, HEAD anonim 403. Tombol buka rapat muncul sebelum antrean selesai. Setelah RQ selesai ada 8 segmen, 97 kata, tanpa label pembicara. Ringkasan ekstraktif 477 karakter, satu tugas tersimpan setelah muat ulang. Ekspor TXT dan MD berhasil. Satu sitasi literal cocok dengan rentang waktu dan klik membuka transkrip. Ekspor akun JSON mencakup segmen, ringkasan, Q&A dan sitasi. Ini belum mengukur WER, kualitas semantik independen, versi setelah koreksi Plus atau percakapan campuran.
- **Pemulihan sebelum hapus.** Cadangan PostgreSQL dan salinan terpisah objek QA disimpan terenkripsi dengan DPAPI di profil Windows operator di luar repo dan host. Pemulihan ke PostgreSQL dan MinIO terisolasi tanpa jaringan luar mencocokkan semua baris 23 tabel, skema, nama objek, tipe dan SHA-256 atas 2.880.078 byte. PostgreSQL 1,76 detik, kedua layanan 3,12 detik sejak mulai lingkungan pemulihan. Waktu ini tidak mencakup pengiriman dan dekripsi. Audio uji terpisah dari dump dan tidak mengubah kebijakan audio pengguna. Salinan masih terikat profil Windows. Jadwal, salinan kedua, RTO/RPO operasional dan pemulihan lintas operator tetap terbuka.
- **Penghapusan.** Edge menghapus rapat, lalu detail, teks dan ringkasan mengembalikan 404 dan daftar kosong. Setelah dua akun uji dihapus, masing-masing mendapat 401. Satu reservasi terkonfirmasi yang kedaluwarsa hilang melalui `cleanup_uploads()`. Seluruh 22 tabel data aplikasi kosong, tabel versi migrasi tetap ada. Aplikasi melihat nol objek dan versi. Daftar multipart ditolak untuk aplikasi dan dikonfirmasi kosong melalui operator MinIO uji.
- **Log.** Pencocokan terbatas pada sepuluh kontainer tidak menemukan nilai akun uji, kata sandi uji, cookie, URL bertanda tangan atau isi sampel yang dicari. Worker mencatat ID rapat dua kali di antara lima UUID. Jangan menyatakan log bebas PII. [#46](https://github.com/mirzasnowy/recaps/pull/46) `ff2622c` menyamarkan deskripsi lama, argumen dan keluaran pengecualian RQ. Uji Redis dan Docker lokal memproses sukses, gagal dan retry. Argumen fixture tidak muncul. Verifikasi pada kandidat staging dan audit jalur log lainnya masih diperlukan.

Pada 02.40 WIB aturan sesi pertama telah dipulihkan. Penyelesaian atas instruksi pemilik memakai pemeriksaan SSH ketat yang sama mulai 06.44. Setelah penghapusan dan penghentian, nol kontainer, jaringan atau volume proyek uji tersisa. Direktori sementara uji dibersihkan. Pukul 06.53.57 WIB tunnel ditutup, seluruh ID dan isi aturan NSG cocok dengan sebelum akses. Tersisa satu aturan SSH /32 dan nol ingress tambahan di daftar keamanan. Belum ada DNS publik, pengiriman email keluar, uji live lewat origin ini, pemulihan terjadwal atau persetujuan undangan.

### Penutupan pendaftaran

[#25](https://github.com/mirzasnowy/recaps/pull/25) `43a13a3` berbasis #21 `efdcefa`. Beranda, harga, login dan formulir menunggu izin eksplisit dari API. Ketika status tidak tersedia, halaman daftar menyediakan percobaan ulang. Jika API menolak setelah formulir terbuka, web menutup formulir dan menghapus tautan daftar. Verifikasi email lama, login dan Mode Privat tetap tersedia.

Windows lokal dengan Edge, Next produksi, FastAPI dan SQLite di memori melalui proxy satu origin mengembalikan 403 tanpa cookie untuk pendaftaran baru. Satu akun dan satu meter uji tetap sama, tanpa token email atau persetujuan tambahan. Login akun lama menghasilkan satu sesi HttpOnly SameSite=Lax dan `/me` 200. Penggantian port langsung di Playwright sempat menghasilkan 401 pada `/me`. Hasil 200 diperoleh melalui proxy satu origin.

Regresi lokal mencakup 38 tes API, 32 tes web Edge dengan API simulasi, lint dan build. Termasuk tautan verifikasi, kegagalan opsi, pembatalan pendaftaran saat kirim, tampilan 320 piksel dan keyboard. [CI #25](https://github.com/mirzasnowy/recaps/actions/runs/51988857273) 6/6. [Sesi E5](#sesi-privat-22-pada-27-desember) melengkapi bukti cookie Secure dan PostgreSQL. OAuth nyata dan email masuk belum diuji.

### Latihan rollback terbatas

[PR #35](https://github.com/mirzasnowy/recaps/pull/35) `4e3d8f1`, CI 6/6, memuat [bukti #33](https://github.com/mirzasnowy/recaps/blob/4e3d8f14328835a38b93307687acd87250ff3627/docs/legacy/handover.md#latihan-rollback-b07-di-e5-26-desember-2026). API, stream dan worker E5 berpindah dari `45c9f0e` ke `a2e018b` lalu kembali. Checksum arsip cocok, backup sebelum migrasi pulih ke DB terpisah dan penanda skema berbeda pada salinan menghentikan rollback dengan kode 5. Setelah gangguan Redis, readiness 503 pulih ke 200. Skema sumber tetap 0007. Web memakai image awal. Empat detik terukur untuk satu pemulihan terbatas.

Perbandingan Git dari `45c9f0e` ke `eb82053` menunjukkan API, web, skrip backup, restore dan pemeriksaan rollback identik. Ketiga skrip juga identik pada `a2e018b`. Penguncian, migrasi yang mengubah skema, rollback web dan objek, serta pemulihan terjadwal luar host tetap perlu dibuktikan di staging.

### Pemetaan draf lokal

Nomor berikut menghubungkan 51 butir yang berasal dari draf root dengan arsip pada `287a8b9`. Gunakan kolom kiri untuk mencari bukti terkini. Dua index lama di `45c9f0e` memuat 25 dan 12 perubahan gabungan. Pertahankan keduanya beserta terjemahan dan rancangan operasi lokal. Verifikasi isi aplikasi pada masing-masing PR sebelum integrasi.

| Baris acuan | Baris pada `287a8b9` | Dasar keputusan |
| --- | --- | --- |
| 1–8, 11, 14 | 1–8, 10, 12 | Status sama, termasuk pemeriksaan #21 yang berlaku untuk `efdcefa`. |
| 9–10 | 9 | Latihan #35 terverifikasi. Syarat operasi lanjutan tercatat di B07 dan baris 23. |
| 12–13 | 11 | Build ARM64 lulus. Digest dan beban worker bersama stream di origin masih terbuka. |
| 15–19, 20 | 13–17, 18–19 | Bukti dasar sama. Satu butir A1 lokal merangkum pembuatan resource dan kegagalan alokasi. |
| 21–25, 26 | 20, 21 | Butir 24 lulus melalui uji privat #22. Operasi permanen, migrasi ke origin berikutnya dan TLS publik tetap terbuka. |
| 27–35 | 22–30 | Butir 30 kini lulus pada kandidat E5 privat. Bukti sintetis dan pesan TEST lama berlaku pada latihan masing-masing. |
| 36–37 | 5, 31 | Regresi RAG mengulang cakupan B10. Pengukuran ARM #32 dan #39 sintetis. Validasi independen dengan peserta tetap terbuka. |
| 38–42 | 31–35 | Status sama. Retensi, perangkat fisik dan confidence masih memerlukan bukti. |
| 43–45 | 33, 36 | #27 memeriksa API. #36 `016b3b4` memeriksa Edge dan PostgreSQL pada dua sesi dengan audio sintetis. Konflik dua perangkat belum diuji. |
| 46–47 | 37 | #30 dan #42 membuktikan revisi sitasi dan konfirmasi lokal pada cabang masing-masing. Kode API dan web berbeda di #43. |
| 48–51 | 38–41 | Hasil teks sintetis tetap terbatas. Evaluasi pengguna, observability lanjutan dan pilot menunggu bukti atau izin. |

Bukti #22 menggerakkan kluster 1–10, 12–14 dan 16 sesuai lingkup uji. Analitik produk dan pilot (11 dan 15) belum dijalankan. Lanjutkan butir 28 dengan cadangan terjadwal dan pemulihan dari kedua penyedia. Alarm dan pemulihan origin serta rollback kandidat mengikuti sebelum staging terbatas. [#37](https://github.com/mirzasnowy/recaps/issues/37) masih memerlukan percakapan campuran manusia dan pengukuran ARM.

## Basis dan CI per PR

Pakai tabel ini untuk menemukan kode dan hasil uji. Setiap PR menyumbang bukti ke [daftar resmi](checklist.md). Cabang tugas boleh memuat salinan dokumen lama. Hindari menghitung ulang progres dari salinan tersebut.

**Tahan beta dan rilis.** [#21](https://github.com/mirzasnowy/recaps/pull/21) `efdcefa` OPEN, CLEAN, [CI](https://github.com/mirzasnowy/recaps/actions/runs/51957082264) dan [CodeQL](https://github.com/mirzasnowy/recaps/actions/runs/51957082136) 9/9 lulus. Cabang ini sudah memuat `main` di `5d16445`. Selisih terhadap head lama `45c9f0e` hanya dua baris README. Semua PR produk di bawah masih terbuka dan memuat basisnya. CI berlaku per SHA. Uji gabungan privat belum membuktikan satu SHA rilis dengan CI, rollback, backup dan alarm lengkap.

| PR | Head | Basis | Lingkup | CI |
|---|---|---|---|---|
| [#23](https://github.com/mirzasnowy/recaps/pull/23) | `046b45d` | #21 | ONNX | 6/6 |
| [#24](https://github.com/mirzasnowy/recaps/pull/24) | `6326eec` | #21 | Readiness | 6/6 |
| [#25](https://github.com/mirzasnowy/recaps/pull/25) | `43a13a3` | #21 | Pendaftaran API dan web | 6/6 |
| [#26](https://github.com/mirzasnowy/recaps/pull/26) | `78c8d6d` | #21 | Mount privat | 6/6 |
| [#27](https://github.com/mirzasnowy/recaps/pull/27) | `82ad6e0` | #21 | Dua koreksi Plus | 6/6 |
| [#30](https://github.com/mirzasnowy/recaps/pull/30) | `992913a` | #21 | Versi sitasi | 6/6 |
| [#32](https://github.com/mirzasnowy/recaps/pull/32) | `9a5a498` | #21 | Evaluasi Base ARM | 6/6 |
| [#35](https://github.com/mirzasnowy/recaps/pull/35) | `4e3d8f1` | #21 | Latihan rollback E5 | 6/6 |
| [#36](https://github.com/mirzasnowy/recaps/pull/36) | `016b3b4` | #21 | Latihan Plus | 6/6 |
| [#39](https://github.com/mirzasnowy/recaps/pull/39) | `c791cbc` | #32 | Evaluasi Small ARM | 6/6 |
| [#40](https://github.com/mirzasnowy/recaps/pull/40) | `78e8887` | #39 | Deteksi bahasa opsional | [6/6](https://github.com/mirzasnowy/recaps/actions/runs/51958203104) |
| [#42](https://github.com/mirzasnowy/recaps/pull/42) | `53d201a` | #30 | Koreksi Plus dan revisi tugas | 6/6 |
| [#45](https://github.com/mirzasnowy/recaps/pull/45) | `2e957ac` | #26 | Startup privat dan memori ONNX | 6/6 |
| [#46](https://github.com/mirzasnowy/recaps/pull/46) | `ff2622c` | #21 | Privasi log worker | [6/6](https://github.com/mirzasnowy/recaps/actions/runs/52028994309) |
| [#47](https://github.com/mirzasnowy/recaps/pull/47) | `a46efe4` | #21 | Preview Windows | [6/6](https://github.com/mirzasnowy/recaps/actions/runs/52029001565) |
| [#48](https://github.com/mirzasnowy/recaps/pull/48) | `8054747` | #21 | Backup terenkripsi ke dua tujuan | [Cek pada head PR](https://github.com/mirzasnowy/recaps/pull/48/checks) |

### Validasi lokal setelah sesi privat

[#46](https://github.com/mirzasnowy/recaps/pull/46) lulus 31 tes API. Worker RQ lokal masih menyimpan hasil sukses dan status gagal. Dua percobaan gagal terlihat lewat ID job tanpa memuat argumen QA. Uji pembanding pertama memakai callable fixture yang ditolak RQ. Setelah koreksi fixture dan pembacaan status retry langsung dari Redis, semua pemeriksaan lulus.

[#47](https://github.com/mirzasnowy/recaps/pull/47) menyiapkan preview Windows lewat `powershell.exe -NoProfile -File scripts/preview-windows.ps1` setelah dependensi terpasang. Uji `-ApiPort 8326 -WebPort 3326 -Smoke` lulus dari startup sampai penghentian. Kedua port uji bebas setelahnya. Preview tetap memakai loopback dan data lokal.

[#48](https://github.com/mirzasnowy/recaps/pull/48) menulis dump PostgreSQL terenkripsi ke dua remote rclone dan membaca ulang checksum sebelum menandai keberhasilan. Di Docker tanpa jaringan, kedua tujuan lokal dipulihkan ke database terpisah. Total 501 baris dan relasi pemilik cocok dari masing-masing salinan. Tujuan kedua sengaja dibuat gagal dan penanda terakhir tidak berubah. Pengujian awal memperbaiki CRLF dan izin eksekusi fixture. Uji ini melengkapi latihan E5 dan belum membuktikan pemulihan cloud terjadwal.

Gunakan [issue #22](https://github.com/mirzasnowy/recaps/issues/22) untuk melacak rincian operasional staging. Perbarui bukti di #43 ketika kriteria terpenuhi.

**Periksa lagi setiap kali head berubah.** Buka [PR aktif](https://github.com/mirzasnowy/recaps/pulls) atau jalankan `gh pr list --limit 100 --json number,baseRefName,headRefName,headRefOid,mergeStateStatus` dan `gh pr checks NOMOR`. Setelah fetch, periksa `git merge-base --is-ancestor origin/BASE HEAD_SHA` untuk setiap pasangan. Kode keluar 0 membuktikan cabang sudah memuat basis. Tiga pembaruan Dependabot tetap gagal meski sudah sinkron. Docker #5 tidak menemukan paket ONNX Runtime untuk Python 3.15. Web #14 melaporkan TS2882 pada impor globals.css dan #16 konflik dependensi ESLint. Docker #14 dan #16 juga gagal. Tinjau setiap upgrade terpisah.

### Prioritas ASR

[Job #39](https://github.com/mirzasnowy/recaps/actions/runs/51957183446/job/160642054511) `c791cbc` selesai. Whisper Small CPU int8, ARM64 native. Angka di tiap sel adalah galat/kata, WER dan RTF. Kedua kelompok memakai suara sintetis. #39 hanya mengukur model default.

| Kelompok | Indonesia | Inggris | Campuran |
|---|---|---|---|
| 10 panjang | 147/756 · 19,44% · 0,241 | 5/660 · 0,76% · 0,211 | 371/608 · 61,02% · 0,407 |
| 5 pendek | 4/35 · 11,43% · 0,457 | 0/15 · 0% · 0,544 | 33/49 · 67,35% · 0,372 |

[Run sebelumnya](https://github.com/mirzasnowy/recaps/actions/runs/51952245616/job/160626524985) di `6f7fdaa` mencatat 358/608 (58,88%) untuk campuran panjang. Hanya README berubah. Kedua run gagal target 35%. Variasi hasil perlu diukur ulang.

[PR #40](https://github.com/mirzasnowy/recaps/pull/40) `78e8887` menambahkan `ASR_MIXED_DETECTION` untuk unggahan mixed saja. Default mati. Windows, Small int8 dua thread, 12 rekaman manusia pertama dari masing-masing arsip dev [Google FLEURS](https://huggingface.co/datasets/google/fleurs) (CC BY 4.0). Audio mono 16 kHz, tiap rekaman diproses sendiri, normalisasi [WER](../../eval/asr/wer.py). Bandingkan dengan `6f7fdaa` pada sampel yang sama.

| Bahasa rekaman di mode mixed | WER awal | WER kandidat | RTF awal → kandidat |
|---|---|---|---|
| Indonesia | 43/202 (21,29%) | 43/202 (21,29%) | 0,444 → 0,458 |
| Inggris | 90/215 (41,86%) | 19/215 (8,84%) | 0,999 → 0,532 |

Ruff dan dua tes pemilihan bahasa lulus. Dua rekaman melalui fungsi aplikasi lokal dari reservasi, penyimpanan, konfirmasi, FFmpeg, worker inline hingga ringkasan ekstraktif, Q&A dengan satu sitasi per contoh, ekspor dan hapus lulus. SQLite dan embedding hashing. Belum melalui browser, login atau layanan cloud. [#37](https://github.com/mirzasnowy/recaps/issues/37) masih terbuka. Uji rekaman panjang berizin dengan pergantian bahasa dalam satu percakapan. Periksa nama, angka, bahasa keliru, waktu dan beban ARM sebelum mengaktifkan fitur. Live belum berubah.

### Pemeriksaan kandidat Community

**Berlaku hanya untuk [#21](https://github.com/mirzasnowy/recaps/pull/21) pada `efdcefa1cab75d108a9faccd189422293321fca5` terhadap main `5d16445`.** Diperiksa 26 Desember 2026. Ulangi sebelum merge jika basis atau head berubah, termasuk sesudah integrasi PR turunan. Pemeriksaan ini tidak menyetujui merge, staging atau rilis.

- [CI](https://github.com/mirzasnowy/recaps/actions/runs/51957082264) dan [CodeQL](https://github.com/mirzasnowy/recaps/actions/runs/51957082136) memakai head yang sama. Sembilan check lulus. [API PostgreSQL](https://github.com/mirzasnowy/recaps/actions/runs/51957082264/job/160641733411) menjalankan migrasi 0001–0007, turun sampai awal dan naik lagi. Restore ke DB terpisah dan pemeriksaan isi yang diubah dengan jumlah baris sama lulus.
- API memakai lock uv dengan instalasi frozen. Kedua npm ci lulus. Dependensi langsung web dan ekstensi cocok dengan lock masing-masing. Dari 477 entri web dan 72 ekstensi, enam tanpa integrity terpisah merupakan paket opsional bawaan Tailwind WASI yang sudah ada di main. Tiga lock Terraform menetapkan OCI 7.32.0. Upgrade Dependabot #5, #14 dan #16 yang gagal terpisah dari kandidat.
- Secret scanning GitHub aktif, nol peringatan terbuka saat pemeriksaan. Tinjauan jalur 321 berkas tidak menemukan state, plan, kunci, dump, rekaman atau direktori kerja lokal. Tidak ada tautan lampiran GitHub di isi PR, komentar atau review dan tidak ada artefak terunggah pada dua run. Dari 244 berkas dalam diff, 14 biner berupa tujuh PNG, enam WebP dan satu WOFF2. Format cocok. Tidak ditemukan penanda EXIF, XMP atau chunk teks PNG. Pemeriksaan metadata dan peringatan ini tidak menjamin seluruh isi bebas rahasia atau seluruh dependensi aman.

### Batas staging

Gunakan [bukti dan biaya sesi terbaru](#rekonsiliasi-27-desember-2026). Perubahan jaringan untuk uji bersifat sementara. Tidak ada endpoint aktif untuk pengguna setelah penghentian stack.

Latihan #33 dan #34 sudah berakhir. Dua email TEST dikonfirmasi pemilik. Tunggu bukti cadangan terjadwal luar host, alert saat gangguan dan pemulihan, SMTP aplikasi, uji perangkat fisik, rollback perubahan skema dan layanan live. Target penghentian E5 dan boot 20 Januari 2027 pukul 12.00 WIB setelah verifikasi pemulihan dan izin. DNS hanya oleh operator yang ditunjuk.

## Posisi branch dan bukti

Branch `feat/community-screens` adalah [PR #21](https://github.com/mirzasnowy/recaps/pull/21) menuju `main`. Periksa ulang dengan `gh pr view 21 --json state,headRefOid,mergeable` dan `gh pr checks 21`. Pertahankan batas [pemeriksaan kandidat](#pemeriksaan-kandidat-community).

**Acuan kerja** — [checklist closed beta](checklist.md). B05, B08 dan B12 telah berubah di `4c347e9` dan `db1185b`. B10 menahan jawaban sampai ada kutipan sumber (`740871a`), evaluator menolak data parsial (`be7a921`) dan kegagalan penghapusan bisa dicoba ulang (`40a4d48`). Staging tetap diperlukan. Sertakan migrasi 0004–0007. Pengujian Windows di `e9de4ef` menjalankan 125 tes API sukses dan satu dilewati. Edge lokal menjalankan tiga tes preview audio/dokumen, serta satu simulasi UI Plus/downgrade. Tiga tes preview diulang dan lulus pada `e32f49c` setelah pembaruan ranking. Empat tes Edge tambahan lulus untuk tamu tanpa API, simulasi layar ponsel, kegagalan unduh Whisper dan sinkronisasi eksplisit. Perangkat fisik belum diuji. Jangan ikutkan terjemahan lokal lain, ekspor sesi atau draft operasi tanpa peninjauan terpisah.

Untuk latihan pertama, jalankan [preview lokal](runbook.md#preview-lokal) lalu ikuti [unggahan Cloud](architecture.md#jejak-unggahan-cloud). Tes [Referensi](../../apps/web/tests/preview.spec.mjs) mencakup dokumen melampaui batas. Sebelumnya halaman menampilkan `document_limits` dan pesan sedang diindeks bersamaan. Perbaikan `7a0f35f` mengikuti status daftar dokumen dan menjelaskan cara membagi file.

| Permukaan | Uji terakhir yang diketahui |
|---|---|
| API | Di `apps/api`, `.\.venv\Scripts\ruff.exe check . --no-cache` dan `.\.venv\Scripts\python.exe -B -m pytest -o addopts= -q -p no:cacheprovider` lulus. Pada `40a4d48`, 116 tes lokal lulus memakai SQLite dan FakeASR. Satu tes Redis dilewati tanpa RECAPS_TEST_REDIS_URL. Ada peringatan deprekasi TestClient/httpx. |
| Web | Di `apps/web`, `npm.cmd run typecheck` dan `npm.cmd run lint` lulus. Edge lulus 11 tes preview dengan WAV sintetis termasuk unggah, WebSocket, dan batas dokumen. Tes Whisper offline terpisah lulus untuk file dan rekaman WebM. Unduhan model sempat timeout dan satu permintaan sesi terputus sebelum pengujian ulang berhasil. Lihat [perintah dan prasyarat](runbook.md#latihan-referensi). |
| Tencent | 168 respons sukses pada QA internal, 4 pengguna simulasi p95 27,6 ms (43,1 request/detik). FakeASR, belum ada pengukuran transkripsi, trafik publik atau kapasitas Oracle. Restore PostgreSQL sintetis memulihkan empat akun, empat rapat dan 12 segmen beserta kepemilikan dan teks. Satu run gagal karena CRLF, lalu berhasil dengan LF. Tes Postgres mengizinkan tepat 2 dari 12 reservasi biaya bersamaan pada batas dua permintaan. |
| Workflow | [CI](../../.github/workflows/ci.yml) membangun web/API/extension, menjalankan migrasi serta drill restore di Postgres dan Playwright. [CodeQL](../../.github/workflows/codeql.yml) analisis statis, bukan audit menyeluruh. [CD](../../.github/workflows/cd.yml) membatasi publikasi image lewat variabel repository dan tidak lagi melakukan deploy SSH. Deploy Oracle masih tertahan B07 dan B13. |

## Infrastruktur dan urutan lanjut

Setelah commit dokumentasi awal, perbaikan pertama B01 memisahkan parser dokumen
ke subprocess dan membatasi input, teks, halaman, ekspansi DOCX dan jumlah chunk.
`uv run pytest -q -p no:cacheprovider tests/test_document_limits.py` menjalankan
regresi khusus. Bagian audio kini memakai probe terbatas dan decode satu thread.
Ruff dan 76 tes API lokal lulus setelah perubahan. Jalankan
`uv run pytest -q -p no:cacheprovider tests/test_audio_limits.py` untuk WAV/WebM,
batas unduhan dan input yang ditolak. Batas proses Linux serta beban media nyata
masih perlu dibuktikan pada image ARM. B02 menambah migrasi `0004_upload_reservations`,
batas kapasitas, konfirmasi idempotent dan [timer cleanup](../../ops/recaps-uploads.timer).
Regresi lokal ada di [tes reservasi](../../apps/api/tests/test_upload_reservations.py).
Buktikan S3 dengan PUT kondisional dan signed length, cleanup, atomisitas Postgres
serta gangguan antrean di staging. URL yang terbit sebelum migrasi tidak punya
reservasi dan harus kedaluwarsa sebelum cutover. Inventaris lama secara baca-saja
sebelum cleanup manual. Periksa sisa B01–B13 sebagaimana dicatat
di [blockers](blockers.md). [Apply](oracle-terraform.md) sudah berjalan sebagian. Baca [hasil evaluasi](asr-evaluation.md) sebelum mengusulkan rilis.

### Pemulihan sintetis 26 Desember WIB

Drill operator satu kali dengan PostgreSQL 16 pgvector, Docker Windows tanpa jaringan, 500 baris sintetis dan satu baris baru sesudah pg_dump -Fc. AES-256-GCM dengan nonce acak dan kunci khusus tersimpan privat di laptop. Objek 2.513 byte dikirim terpisah ke bucket privat OCI serta direktori privat Tencent. Masing-masing diunduh kembali dan diverifikasi tag serta SHA-256 ciphertext dan dump. Prefiks checksum sama pada kedua tujuan, `8192effdf361` dan `ad9a4fe9e06d`. pg_restore ke dua DB baru, count, sum dan waktu snapshot cocok. OCI 3,596 detik dan Tencent 1,831 detik dari download sampai verifikasi lokal. Satu baris pascasnapshot tidak ikut. Ini tidak menetapkan RPO maksimum ataupun RTO layanan. Belum ada sumber DB Oracle, timer backup, pemulihan kunci saat laptop hilang, atau uji migrasi kandidat. Tidak ada data pengguna dalam drill.

### Urutan lanjut

1. Tencent Jakarta 2 vCPU/2 GB ditujukan untuk pemantauan eksternal, peringatan, status, backup sekunder terenkripsi dan tugas ringan. Menurut inventaris sesi terdahulu, Caddy dan NATS di sana milik layanan relay terpisah. Perlakukan port 80/443 sebagai milik relay. Inventaris bersihkan hanya stack QA terisolasi bila masih aktif dan disetujui. Jangan menyentuh proyek Compose relay.
2. Trial terverifikasi melalui Organizations sampai 24 Januari 2027 WIB. Jaringan, bucket privat, alarm budget dan monitor pendukung aktif. A1 gagal karena kapasitas. Domain hingga 25 Desember 2027 menurut pemilik.
3. Kerjakan [blocker](blockers.md) sesuai urutan B01–B13. Jalankan regresi dan perbarui status setelah bukti. Rilis berbayar serta cloud publik tetap tertutup.
4. Batasi uji privat sesuai persetujuan yang masih berlaku. Verifikasi biaya, firewall, Docker, ARM native dan origin privat sebelum mengusulkan akses staging ke operator DNS.
5. Ulangi drill luar host dengan backup terjadwal, uji gangguan origin dan pemulihan, Grafana dan email, SMTP aplikasi, integrasi storage, penghapusan, evaluasi ARM dan biaya. Bukti sintetis Tencent di [observability](observability.md) tidak menutup pengujian staging. Jangan undang atau merge.
6. Jika akses operator lama tidak lagi dipercaya, cabut aksesnya dan rotasi deploy SSH, token extension, SMTP, kredensial storage, webhook Stripe, kunci LLM serta webhook monitoring yang pernah dibagikan. Kunci OCI yang ada dipertahankan untuk pekerjaan ini. Rotasi OCI hanya jika diperlukan dan disetujui. Invalidasi sesi terdampak dan periksa audit sumber.

Jangan commit file env/plan/state/backup, jangan memakai kredensial produksi untuk tes, jangan menurunkan migrasi atau memulihkan ke DB aktif otomatis, jangan memperluas kuota atau menerbitkan DNS sebelum persetujuan. Risiko terbesar saat ini ialah DoS parser/media dan penyimpanan, entitlement billing, serta biaya provider dan privasi. Rincian [keamanan](security.md).
