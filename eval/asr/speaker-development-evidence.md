# Bukti pengembangan diarization

## Baseline dan pembatasan label

[Audit berpasangan 50 kasus](https://github.com/mirzasnowy/recaps/actions/runs/52628063983) membandingkan audio dan anotasi yang sama. DER turun dari 45,16% ke 24,00%, JER dari 53,05% ke 49,94%, label berlebih dari 28 ke 3 kasus, dan jumlah tepat dari 10/50 ke 16/50. DER setelah Whisper masih 55,04% pada 12 kasus. [Protokol rilis](speaker-release-gate.md) memisahkan data pengembangan dari uji akhir. Tidak ada hasil produksi dari set ini.

[Kalibrasi ambang](https://github.com/mirzasnowy/recaps/actions/runs/52674453186) pada pasangan lain di set pengembangan menunjukkan DER 24,11% ke 23,84% pada ambang 0,86. JER naik dan jumlah tepat tetap 16/50. Ambang lama dipertahankan. [Pengujian prototipe tanpa overlap](https://github.com/mirzasnowy/recaps/actions/runs/52677703283) menunjukkan DER dan jumlah tepat tetap, sementara DER setelah Whisper naik sedikit. Perubahan prototipe dikembalikan. Logika interval eksklusif dipakai pada eksperimen pemulihan ucapan.

## Sortformer dan pembicara singkat

Perbandingan ini memakai audio pengembangan dari [Maleo Short 1.5H](https://huggingface.co/datasets/maleo-ai/maleo-short-1.5H) dan RTTM acuan manusia. Model baru memakai [ONNX NVIDIA Sortformer dari konversi yang dipatok](https://huggingface.co/ardaminsin/diar_streaming_sortformer_4spk-v2.1-onnx/tree/a274d1d4033c58f9ba508a4189ecc79995a8d55d). Cache berurutan pada eksperimen hanyalah pendekatan empiris untuk konversi tersebut, tanpa klaim paritas dengan NeMo.

| Uji pada 9 rekaman yang sama | Ukuran | Sherpa | Sortformer |
| --- | --- | ---: | ---: |
| 24 detik | DER | 27,76% | 14,32% |
| 24 detik | JER | 62,04% | 34,41% |
| 24 detik | Jumlah tepat | 2/9 | 7/9 |
| Rekaman penuh 507 detik | DER | 25,83% | 16,59% |
| Rekaman penuh 507 detik | JER | 55,69% | 38,77% |
| Rekaman penuh 507 detik | Jumlah tepat | 5/9 | 4/9 |
| Rekaman penuh 507 detik | Pembicara singkat ditemukan | 1/7 | 3/7 |
| Rekaman penuh 507 detik | DER saat overlap | 38,99% | 34,40% |

[Cuplikan 24 detik](https://github.com/mirzasnowy/recaps/actions/runs/52679763664) dan [dua hingga tiga potongan per rekaman penuh](https://github.com/mirzasnowy/recaps/actions/runs/52681522566) adalah uji berbeda. Pada uji penuh masing-masing model memakai input dan referensi yang sama. Puncak RAM kedua model dalam satu proses 1.134 MiB, dengan satu CPU dan RAM 2.300 MiB. Sortformer memiliki maksimal empat kanal keluaran. Belum ada bukti mendeteksi lebih dari empat orang atau memenuhi angka ketepatan hitungan untuk rilis. Penggantian model bawaan belum dilakukan.

## Pengulangan yang terarah pada jalur unggah

[Run jalur unggah](https://github.com/mirzasnowy/recaps/actions/runs/52681522750) menguji eksperimen dengan pengulangan yang dibatasi pada 12 cuplikan Inggris dengan 1.176 kata acuan. WER berbasis waktu tanpa identitas turun dari 47,11% ke 45,58%. Jumlah kata hilang turun 314 ke 295, kata tambahan tetap 77, dan tidak ada cuplikan memburuk. DER interval setelah Whisper turun dari 40,31% ke 39,40%. RTF gabungan naik dari 0,437 ke 0,597. Ketepatan jumlah tetap 1/12. Eksperimen tidak mengubah teks lama dan hanya berlaku untuk unggahan dengan model pembicara yang dikonfigurasi. Opsi `DIARIZATION_SPEECH_RECOVERY` bawaan mati. Belum ada bukti alur pemulihan bilingual.

[Uji sumber daya](https://github.com/mirzasnowy/recaps/actions/runs/52681522579) menyelesaikan unggahan 30 menit pada 1 CPU dalam 535 detik dengan batas 2.300 MiB. Peak cgroup 2.294,73 MiB, sekitar 5,27 MiB tersisa. Audio senyap dua detik menghasilkan nol segmen. Ini satu pengukuran, bukan bukti P95 atau headroom produksi. Uji tahap terpisah diperlukan untuk memilih optimasi memori sebelum menjalankan ulang jalur gabungan.

## Perbandingan lanjutan dan kandidat memori

[Run 27 kasus](https://github.com/mirzasnowy/recaps/actions/runs/52684105526) mencakup Indonesia beracuan manual, Indonesia beracuan kanal, Inggris dan bilingual rakitan. Pada 26 rekaman hingga empat orang, DER berubah dari 22,99% ke 22,73% dan JER dari 50,50% ke 41,39%. DER Inggris dan bilingual memburuk. [Gabungan model](https://github.com/mirzasnowy/recaps/actions/runs/52685016357) menurunkan DER 23,18% ke 22,38% pada semua 27 kasus, tetapi ketepatan jumlah turun dari 13/27 ke 12/27. [Penyambungan label dan konsolidasi](https://github.com/mirzasnowy/recaps/actions/runs/52687157461) mencapai 28,35% DER dan 12/30 tepat, dibanding Sherpa 26,96% dan 13/30. Ketiga pendekatan belum memenuhi gerbang.

[Uji tanda baca dan pemulihan kata berlabel](https://github.com/mirzasnowy/recaps/actions/runs/52686813044) pada 1.176 kata acuan bahasa Inggris mengukur tcpWER 43,88% sebelum dan 41,33% setelah pemulihan dalam satu run. Cakupan label 95,71% pada kata yang dikenali dan cakupan timestamp kata asli 92,84%. Ketepatan label pada semua kata acuan dan kualitas bahasa lain masih terbuka.

[Pemeriksaan kecocokan kata dan pembicara](https://github.com/mirzasnowy/recaps/actions/runs/52719825392) pada 12 cuplikan memakai pasangan kata identik satu ke satu dalam 500 ms. Dari 1.041 kata acuan di luar overlap, 681 ditemukan pada jalur awal dan 707 setelah pemulihan. Jumlah kata cocok yang punya label naik 671 ke 697. Label benar pada 656 dari 671 kata berlabel dan 682 dari 697 setelah pemulihan. Kata yang tidak dikenali tetap masuk pengukuran tcpWER. Hasil ini diagnostik untuk Inggris.

[Pemulihan celah 800 ms](https://github.com/mirzasnowy/recaps/actions/runs/52722769562) memakai seed yang sama di tiga jalur. Pada 1.176 kata acuan, jalur awal memiliki 512 kesalahan tcpWER, pemulihan 1.200 ms memiliki 482 dan pemulihan 800 ms memiliki 481. Kedua jalur pemulihan menghasilkan 57 sisipan. Selisih satu kata belum mendukung perubahan konfigurasi.

[Isolasi memori](https://github.com/mirzasnowy/recaps/actions/runs/52684105533) mengukur puncak Whisper saja sekitar 2.095 MiB dan diarization saja sekitar 645 MiB. [Pelepasan Whisper sebelum diarization](https://github.com/mirzasnowy/recaps/actions/runs/52684338947) menjaga checksum segmen, sementara kedua jalur masih mencapai sekitar 2.296 MiB. [Eksperimen potongan 4 menit](https://github.com/mirzasnowy/recaps/actions/runs/52685279119) menurunkan puncak menjadi sekitar 1.174 MiB pada 30 menit tanpa OOM. Waktu proses menjadi 1.075 detik dan checksum transkrip berubah. Uji aplikasi beracuan kata mengukur perubahan itu pada [run lanjutan](https://github.com/mirzasnowy/recaps/actions/runs/52688338000). Konfigurasi eksperimental bawaan mati dan hanya berlaku pada unggahan dengan bahasa Indonesia atau Inggris yang dinyatakan serta model pembicara aktif.

Pada EN2002c, potongan 4 menit menurunkan puncak cgroup dari 2.297 ke 1.429 MiB (37,8%) tanpa OOM. Waktu naik dari 550 ke 631 detik dengan satu CPU. Dari 6.982 kata acuan, jarak edit per interval tetap 30 detik turun dari 2.920 ke 2.447 (41,82% ke 35,05%). Pada hasil awal, hanya jalur potongan yang menyimpan skor sambungan. Probe lanjutan memakai posisi sambungan dan checksum WAV yang sama pada kedua jalur. Jarak edit ini memakai pusat segmen untuk kata hasil Whisper. Skor ini hanya mengukur kesalahan teks dan waktu secara kasar. [Run berpasangan EN2002c](https://github.com/mirzasnowy/recaps/actions/runs/52688338000).

Pada rapat kedua TS3003c, puncak cgroup turun dari 1.918,0 ke 1.226,3 MiB tanpa OOM dan RTF berubah dari 0,458 ke 0,461. Namun jarak edit naik dari 1.004 ke 1.067 dari 3.761 kata acuan. Pada jendela lima detik di kedua sisi setiap batas, kesalahan naik 51 ke 53 dari 172 kata. Probe lanjutan menambahkan kondisi dengan konteks paling banyak 40 kata dari potongan sebelumnya. Konteks dilepas setelah jeda, dan teks konteks tidak disertakan ke artefak. [Run dua lokasi](https://github.com/mirzasnowy/recaps/actions/runs/52715771229).

Pada TS3003c dalam satu run, kesalahan 1.025 pada unggahan utuh, 1.080 dengan potongan empat menit dan 1.078 dengan konteks. Kesalahan dekat sambungan 51, 53 dan 48. Enam potongan menerima konteks. Puncak cgroup 1.918,3, 1.297,3 dan 1.165,6 MiB, tanpa OOM. Unggahan utuh dari run sebelumnya menghasilkan 1.004 kesalahan pada audio dan acuan yang sama. Probe lima menit memakai dua seed decoder tetap untuk memisahkan efek panjang potongan dari variasi hasil pencarian. [Run konteks](https://github.com/mirzasnowy/recaps/actions/runs/52718731467).

[Uji lima menit dengan dua seed](https://github.com/mirzasnowy/recaps/actions/runs/52720775457) pada TS3003c menurunkan RAM sekitar 639–910 MiB. Kesalahan teks 1.025 ke 1.066 untuk seed 42 dan 1.004 ke 985 untuk seed 100, dari 3.761 kata. Keempat job selesai tanpa OOM. Opsi berikutnya menjalankan diarization di proses yang keluar sebelum Whisper mulai, untuk mengukur penggunaan RAM dengan dekode audio utuh.

Pada TS3003c, pemisahan proses mempertahankan SHA lengkap segmen dan 1.025 kesalahan teks dengan seed 42. Peak cgroup 1.997,8 MiB, dibanding 1.938,3 MiB pada unggahan utuh dari run sebelumnya dengan checksum WAV yang sama. Keduanya tanpa OOM. Belum ada penghematan RAM pada bukti awal tersebut. [Run pemisahan proses](https://github.com/mirzasnowy/recaps/actions/runs/52723410525).

Pada perbandingan dua pasangan dalam run pemisahan proses, puncak EN2002c 2.083,0 ke 2.078,2 MiB dan TS3003c 1.918,0 ke 1.997,8 MiB. Seluruh job tanpa OOM. Checksum keluaran teks berubah pada kedua pasangan meski seed dan WAV sama. Probe berikutnya membandingkan ekstraksi fitur berbatas pada runner fisik yang sama, dengan parity fitur mel diuji sebelum menjalankan unggahan utuh. [Run pemisahan proses](https://github.com/mirzasnowy/recaps/actions/runs/52723410525).

Tiga fixture numerik uji fitur mel mencakup audio nol, panjang yang tidak kelipatan hop, padding, dan perubahan ukuran jendela. Selisih absolut maksimum ekstraksi per blok terhadap Faster Whisper 1.2.1 adalah 5,96 × 10⁻⁸. Angka ini menguji kesetaraan masukan decoder. Pengukuran RAM, waktu dan transkrip aktual dijalankan dengan kedua container pada satu runner untuk setiap rapat penuh. [Ekstraktor referensi Faster Whisper 1.2.1](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/feature_extractor.py).

[Uji fitur per blok pada runner yang sama](https://github.com/mirzasnowy/recaps/actions/runs/52727227591) mempertahankan checksum lengkap segmen pada dua rapat 30 menit. EN2002c turun dari 2.297,5 ke 1.284,0 MiB dengan RTF 0,305 ke 0,302. TS3003c turun dari 2.137,5 ke 1.271,4 MiB dengan RTF 0,244 ke 0,246. Keempat pengukuran tidak mengalami OOM. Opsi worker `ASR_BLOCKED_FEATURES` disiapkan dengan default mati dan pengukuran berikutnya memakai jalur konfigurasi API asli.

[DiariZen pada enam klip Indonesia](https://github.com/mirzasnowy/recaps/actions/runs/52725971421) mencapai DER 36,52% dan hitungan tepat 3/6, dengan RTF 3,157 dan puncak 1.093,2 MiB. Pada PCM yang sama, Sortformer mencapai 28,74% dan 2/6. Sherpa mencapai 32,90% dan 4/6. DiariZen melebihi target waktu dan tidak dipilih sebagai kandidat rilis.

Penggabungan jendela bilingual sudah dikeluarkan dari aplikasi. Pada tiga rekaman rakitan, RTF turun dari 1,922 ke 1,491, sementara DER setelah ASR naik dari 42,57% ke 46,06% dan token transkrip turun dari 345 ke 306. Pada satu rekaman TTS yang diuji, DER naik dari 59,81% ke 71,73%. Hasil tidak mendukung pemakaian pendekatan ini. [Uji penggabungan jendela bilingual](https://github.com/mirzasnowy/recaps/actions/runs/52689409967).

[Koreksi label pada 28 rekaman Indonesia](https://github.com/mirzasnowy/recaps/actions/runs/52716319139) menguji dua ambang terhadap RTTM manusia. Kedua variasi menjaga semua label asli dengan DER 36,40%, JER per pembicara 62,34% dan hitungan tepat 7/28. Pada 16 rekaman tambahan, DER 38,82% dan hitungan tepat 2/16. RTF naik dari 0,084 ke 0,087. Kode evaluasi ini tidak digunakan oleh aplikasi.

[Sortformer pada 28 rekaman Indonesia](https://github.com/mirzasnowy/recaps/actions/runs/52717283639) memakai checksum PCM yang sama dengan studi sebelumnya. Dibanding Sherpa mentah, DER 36,32% ke 29,26%, JER per pembicara 62,13% ke 49,17%, pembicara singkat ditemukan 2/15 ke 5/15, dan jumlah tepat 7/28 ke 8/28. Pada 21 rapat hingga empat pembicara, DER 33,44% ke 24,14% dan jumlah tepat 6/21 ke 8/21. Pada tujuh rapat dengan lima pembicara, Sortformer tepat 0/7. Memilih Sortformer hanya saat mendeteksi lebih banyak pembicara dengan dukungan cukup memberi 9/28 tepat, tetapi DER 31,74%. Puncak proses pembanding 1.294 MiB. Eksperimen lanjut menghubungkan potongan berdasarkan kecocokan suara dan waktu pada seluruh rekaman sambil menjaga suara yang berbeda dalam potongan yang sama tetap terpisah.

[Penghubung label satu rekaman](https://github.com/mirzasnowy/recaps/actions/runs/52719205723) pada 28 file yang sama mencapai DER 31,24% dan JER 43,06%. Dibanding Sortformer langsung, pembicara singkat ditemukan 9/15 dari sebelumnya 5/15, sedangkan jumlah tepat turun dari 8/28 ke 6/28. Pada tujuh rapat lima orang, DER 39,67%, pembicara singkat ditemukan 4/6 dan jumlah tepat 1/7. Skor set pengembangan ini belum mendukung pilihan model produksi.

Pada audit ulang atas artefak yang sama, gunakan hasil penghubung hanya saat menghasilkan minimal lima identitas dan hitungan Sherpa minimal sama dengan Sortformer. Aturan ini memilih penghubung pada 5/28 rekaman dan memperoleh DER 28,91%, JER 45,97%, hitungan tepat 9/28 dan pembicara singkat 7/15. Aturan dibekukan sebelum menguji 17 klip Maleo lain di luar 28 klip tersebut. Metadata publik belum cukup untuk memastikan bahwa pembicara dan sesi asli berbeda di dua kelompok, sehingga validasi ini tetap pengembangan.

[Validasi pada 17 klip Maleo tanpa PCM dari 28 kasus pertama](https://github.com/mirzasnowy/recaps/actions/runs/52720775474) mengukur Sherpa mentah pada DER 38,92%, JER 58,74% dan hitungan 7/17. Sortformer mencapai 35,08%, 45,09% dan 12/17. Aturan gabungan mencapai 36,02%, 44,26% dan 10/17. Sortformer langsung dan aturan gabungan menemukan 7/8 pembicara singkat. Puncak proses pembanding 1.227,2 MiB. Aturan gabungan belum cukup stabil untuk digunakan.

[Pengisian ucapan yang terlewat pada 17 klip yang sama](https://github.com/mirzasnowy/recaps/actions/runs/52724021988) mengurangi DER dari 35,08% ke 34,88% pada ambang 0,20. Komponen miss turun dari 14,80% ke 14,40% dan false alarm naik dari 8,23% ke 8,27%. Perbaikannya terlalu kecil untuk meluluskan gerbang Indonesia.

[Tiga embedding pada 28 file dan acuan yang sama](https://github.com/mirzasnowy/recaps/actions/runs/52717556736) menguji dua ambang yang sama. WeSpeaker 0,66 menurunkan DER dari 36,32% menjadi 32,20% dan jumlah tepat naik 7/28 ke 12/28 dibanding ambang 0,76. Deteksi pembicara singkat masih 2/15. Pada 16 klip tambahan, DER 38,69% ke 33,55% dan hitungan 2/16 ke 8/16. ERes2Net terbaik mencapai DER 37,19% dan hitungan 7/28. CAM++ terbaik mencapai DER 35,49% dan hitungan 7/28. Ambang 0,66 diuji pada 17 klip lain dengan konfigurasi asli sebagai pembanding.

[Validasi ambang WeSpeaker pada 17 klip lain](https://github.com/mirzasnowy/recaps/actions/runs/52722225455) menunjukkan DER 38,92% ke 37,25%, JER 58,74% ke 53,86% dan jumlah tepat 7/17 ke 10/17 untuk perubahan 0,76 menjadi 0,66. Hasil Sortformer pada PCM yang sama masih lebih baik untuk DER dan hitungan. Ambang bawaan belum diganti.

Audit batas terbaik menggabungkan 45 PCM Maleo dari dua kelompok tanpa duplikasi. Untuk tiap kasus, empat keluaran yang tersedia adalah Sherpa 0,76, Sherpa 0,66, Sortformer langsung dan penghubung global. Memilih keluaran dengan kesalahan DER terkecil setelah melihat acuan hanya memberi DER 27,71%. Memilih jumlah tepat bila tersedia sebelum meminimalkan DER memberi 32/45 tepat dan DER 29,01%. Pada delapan kasus lima orang, batas terbaik adalah 2/8 tepat dan DER 38,74%. Batas optimistis ini memakai jawaban acuan dan berfungsi sebagai diagnosis terhadap strategi pemilihan model yang ada. [Kelompok 28 klip](https://github.com/mirzasnowy/recaps/actions/runs/52719205723) dan [kelompok 17 klip](https://github.com/mirzasnowy/recaps/actions/runs/52720775474).

Uji pengurai ICSI pada dua jendela masing-masing 15 menit memakai XML dari rilis publik. Bed003 memiliki empat pembicara yang sama di RTTM dan STM, 2.813 kata dan 111,727 detik overlap. Bro021 memiliki tujuh label giliran dan lima label kata pada jendela itu, sehingga belum dapat digunakan untuk cakupan dua sampai enam orang dengan referensi yang konsisten. Uji ini belum mengambil atau menjalankan inferensi audio ICSI. [Rilis anotasi manusia dan lisensi ICSI](https://groups.inf.ed.ac.uk/ami/icsi/download/).

[Intake ICSI pada 30 sesi publik](https://github.com/mirzasnowy/recaps/actions/runs/52722769473) menemukan 24 jendela 15 menit dengan label RTTM dan STM yang konsisten, roster sampai enam dan setidaknya satu detik overlap. Lima kasus berbeda label dan satu audio terlalu pendek. Tahap berikutnya menghitung hash PCM yang dinormalisasi pada runner. Masih diperlukan peninjauan independen dan cakupan Indonesia serta bilingual alami sebelum audit rilis.

[Fingerprint ICSI](https://github.com/mirzasnowy/recaps/actions/runs/52724021899) menyelesaikan 24 jendela tersebut. [Daftar calon kelompok Inggris](speaker-icsi-candidates.json) menyimpan hash audio, RTTM dan STM. Belum ada putusan peninjau independen atau hasil inferensi pada 24 jendela itu.

## Skrining bilingual pada podcast Maleo

[Skrining semua 45 klip podcast Maleo](https://github.com/mirzasnowy/recaps/actions/runs/52737393604) memakai segmen pembicara tunggal dari RTTM manusia. Satu klip, POD_005, punya prioritas tinggi dengan estimasi 24 detik Indonesia dan 2,391 detik Inggris pada label pembicara yang berbeda. Empat klip meragukan dan 40 memiliki prioritas rendah. Untuk PCM POD_005 yang sama, DER Sherpa 44,38% dan Sortformer 25,63%. Kedua model salah menghitung jumlah pembicara. Kata Inggris singkat bisa luput dari skrining. Pemeriksaan silang SpeechBrain dan peninjauan acuan belum selesai. Hasil skrining tidak masuk audit holdout.

[Pemeriksaan silang lima klip](https://github.com/mirzasnowy/recaps/actions/runs/52739300937) memakai 414 potongan dari skrining sebagai dasar pemilihan. Pada POD_005, dua pengenal berbeda pendapat di 0:16,972–0:19,363. POD_018 adalah satu-satunya klip dengan usulan bahasa Inggris dari kedua pengenal pada potongan yang sama, 0:02,121–0:05,121, serta usulan Indonesia pada bagian lain. Keyakinan Inggris kedua model masih rendah. Status kedua klip tetap calon peninjauan. Batch berikutnya memakai 20 klip talkshow publik dengan RTTM manual yang berbeda dari 45 audio podcast.

Pada 45 klip podcast identik dari dua run, DER Sherpa 37,30% dan Sortformer 31,46%. JER 60,83% ke 47,61%, hitungan tepat 14/45 ke 20/45, dan pembicara singkat 4/23 ke 12/23. Pada delapan klip lima orang, Sortformer langsung tepat 0/8. Penghubung lintas potongan menemukan 4/6 pembicara singkat pada kelompok lima orang dan memberi DER 40,27%, dengan hanya 1/8 hitungan tepat. POD_018 memiliki tiga pembicara di RTTM. Sortformer memberi dua label dan DER 43,80%. [Run 28 klip](https://github.com/mirzasnowy/recaps/actions/runs/52719205723) dan [run 17 klip](https://github.com/mirzasnowy/recaps/actions/runs/52720775474).

[Uji 20 klip talkshow dengan RTTM manusia](https://github.com/mirzasnowy/recaps/actions/runs/52740031313) memakai empat pendekatan pada PCM yang sama. Puncak proses pembanding 1.288,5 MiB dengan batas kontainer 2.300 MiB.

| Pendekatan | DER | JER | Jumlah tepat | Pembicara singkat | DER overlap | RTF |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sherpa | 24,44% | 46,42% | 8/20 | 1/6 | 29,10% | 0,074 |
| Sortformer | 14,17% | 24,96% | 18/20 | 3/6 | 21,75% | 0,044 |
| Penghubung 20 detik | 14,50% | 22,76% | 9/20 | 4/6 | 26,55% | 0,051 |
| Penghubung 10 detik | 16,14% | 25,71% | 6/20 | 4/6 | 29,67% | 0,059 |

Pada 65 PCM unik, DER gabungan Sherpa 33,96% dan Sortformer 26,96%, P90 55,01% ke 48,56%, jumlah tepat 22/65 ke 38/65, pembicara singkat 5/29 ke 15/29, dan DER overlap 42,04% ke 40,10%. Perbedaan podcast dan talkshow perlu dipertahankan saat membaca agregat. Angka gabungan melewati target DER Indonesia 25% dan belum mencapai target jumlah tepat 70%. Mode bawaan masih sama.

[Skrining bahasa 20 talkshow](https://github.com/mirzasnowy/recaps/actions/runs/52739860572) mencakup 241 potongan. Tidak ada kandidat berkeyakinan tinggi. TSH_020 adalah satu-satunya kandidat meragukan dengan skor Inggris 0,2559 pada 0:00,640–0:03,640 dan skor Indonesia 0,2526. [Daftar kandidat gabungan](speaker-maleo-language-candidates.json) mengikat enam kandidat ke hash PCM, RTTM dan timestamp untuk peninjauan. Ketepatan bahasa dan acuan kata masih terbuka.

[Pemeriksaan ulang enam kandidat dari daftar tetap](https://github.com/mirzasnowy/recaps/actions/runs/52741703987) mereproduksi prediksi SpeechBrain untuk kelima podcast. Pada bagian awal TSH_020, SpeechBrain menduga bahasa Jawa. POD_018 tetap satu-satunya usulan Inggris yang disepakati dua model, dengan keyakinan rendah. Belum ada konfirmasi manusia untuk menyebutnya klip bilingual acuan.

[Penggabungan fragmen pada 65 klip yang checksum-nya sama](https://github.com/mirzasnowy/recaps/actions/runs/52746552283) memperbaiki penghubung awal. DER penghubung 29,11% ke 27,64% dan hitungan tepat 17/65 ke 25/65 dengan penggabungan berbasis waktu. Label berlebih turun 47 ke 38 klip. Syarat kemiripan suara menghasilkan DER 27,87% dan hitungan tepat 22/65. Pada sembilan klip lima orang, varian waktu mencapai DER 39,63% dan jumlah tepat 2/9. Sortformer langsung mempertahankan DER terbaik pada seluruh set, 26,96%, dan hitungan 38/65. Varian berikutnya mempertahankan label Sortformer dan menguji suara tambahan yang berulang dan berbeda secara akustik.

Pada [uji konfigurasi worker](https://github.com/mirzasnowy/recaps/actions/runs/52737393418), TS3003c memakai `ASR_BLOCKED_FEATURES` melalui pengaturan asli. Segmen memiliki checksum yang sama, kesalahan kata 1.025 di kedua jalur, puncak RAM 1.918,5 ke 1.237,7 MiB dan RTF 0,187 di kedua jalur, tanpa OOM. Pengukuran ini terpisah dari skor diarization.

Pada EN2002c dalam run konfigurasi yang sama, RAM turun dari 2.078,4 ke 1.240,8 MiB tanpa OOM. Checksum segmen berbeda dan jarak edit naik 2.798 ke 2.857 dari 6.982 kata acuan. Simpan opsi dalam keadaan mati. Implementasi berikutnya memproses FFT per blok dan mempertahankan ukuran serta tata letak perkalian mel penuh. Tiga fixture kecil sama bit demi bit. Probe rapat panjang menyimpan hash setiap matriks fitur dan checksum segmen untuk memisahkan perubahan fitur dari variasi decoder. [Run konfigurasi](https://github.com/mirzasnowy/recaps/actions/runs/52737393418).

Pada [audit 50 kasus](https://github.com/mirzasnowy/recaps/actions/runs/52628063983), bootstrap yang mengelompokkan sumber yang sama menghasilkan sembilan kelompok sumber. Penurunan DER 21,17 poin memiliki interval bootstrap 95% dari 9,26 sampai 33,02 poin. Perubahan jumlah tepat naik 12 poin dengan interval dari turun 9,26 sampai naik 34,78 poin. Interval ini hanya diagnostik data pengembangan. Di luar set ini masih diperlukan rekaman manusia multibahasa yang dibekukan terpisah sesuai protokol rilis.
