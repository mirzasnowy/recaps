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
