# Evaluasi label pembicara unggahan

Jalankan dari root dengan Python lingkungan API yang sudah memasang ekstra ml.
Worker memakai `DIARIZATION_MODEL_DIR` untuk unggahan Faster Whisper berdurasi 2 detik sampai 30 menit.
Nilai kosong menonaktifkan fitur. Jangan simpan vektor suara antarrekaman.
Label Speaker 1 dan seterusnya mengikuti urutan suara yang teratribusi dalam satu rapat.
Label kosong berarti belum teridentifikasi. Pada suara tumpang tindih hanya satu suara
yang bisa menerima setiap kata. Periksa nama sebelum memakai hasilnya sebagai penugasan.

Gunakan direktori model lokal baca-saja yang memuat dua berkas dari [contoh resmi sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/blob/master/python-api-examples/offline-speaker-diarization.py).
Periksa hash sebelum menjalankan pengujian.

| Berkas | Sumber | SHA-256 |
| --- | --- | --- |
| segmentation.onnx | model.onnx dari [pyannote segmentation 3.0](https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2) | 220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079 |
| embedding.onnx | [WeSpeaker ResNet34](https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx) | 6928c40c3b5c695352998c261cb6f2250c4e52a991e324c0f63c2e10fe7c31f8 |

Data uji berasal dari [AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/) dan
[anotasi only_words](https://github.com/BUTSpeechFIT/AMI-diarization-setup/tree/main/only_words/rttms/test).
Gunakan audio Mix-Headset 16 kHz tanpa konversi. Jangan tambahkan audio atau bobot ke Git.

```sh
set -eu
: "${TMPDIR:?Gunakan direktori sementara privat}"
for id in ES2004a IS1009a EN2002c; do
  curl -fsSL "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/$id/audio/$id.Mix-Headset.wav" -o "$TMPDIR/$id.wav"
  curl -fsSL "https://raw.githubusercontent.com/BUTSpeechFIT/AMI-diarization-setup/main/only_words/rttms/test/$id.rttm" -o "$TMPDIR/$id.rttm"
  set --
  if [ "$id" = EN2002c ]; then set -- --seconds 180; fi
  PYTHONPATH=apps/api python eval/asr/speakers.py "$DIARIZATION_MODEL_DIR" "$TMPDIR/$id.wav" "$@"
done
```

Gunakan `--seconds 180` untuk menguji tiga menit pertama. Metrik DER dihitung dari
durasi ucapan terlewat, ucapan palsu dan salah pembicara dibagi total durasi pembicara.
Pemetaan label optimal satu-ke-satu, toleransi batas nol, suara bersamaan ikut dihitung.
Pengukuran mencakup seluruh interval berkas tanpa UEM dan tanpa menilai teks Whisper.
Laporkan juga jumlah pembicara, waktu proses dan hasil peninjauan label per kata.

## Hasil evaluasi multibahasa untuk PR 98

Pengujian terisolasi dengan satu CPU dan batas memori 2300 MiB, tanpa jaringan selama inferensi.
Pembanding memakai keluaran awal PR 64 (`eefa5a9`) dengan ambang 0,76. Tahap baru
memakai keluaran awal yang sama lalu membandingkan ciri akustik dalam satu rekaman.
Algoritme tidak menerima jumlah orang, nama berkas, bahasa acuan atau batas giliran dari anotasi.
Data ini digunakan untuk pengembangan. Sebagian klip dipakai ulang. Belum ada uji buta independen.

Total 2731,86 detik. Jumlah orang tepat pada 12 dari 13 kasus, sebelumnya 4.
DER gabungan turun dari 25,34% ke 20,66% dengan pembobotan menurut durasi pembicara.
Salah pembicara turun dari 9,72% ke 5,05% dan suara palsu dari 5,66% ke 4,93%.
Ucapan terlewat naik dari 9,97% ke 10,68%. Waktu proses naik dari 314,95 ke 341,07 detik.
Puncak RSS proses untuk seluruh rangkaian termasuk Whisper mencapai 1.687.008 KiB.

| Rekaman | Detik | Acuan | Awal | Baru | DER awal % | DER baru % | Lewat dtk | Palsu dtk | Salah orang dtk | Proses dtk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| en-3 | 25.49 | 3 | 2 | 3 | 37.90 | 5.75 | 1.359 | 0.022 | 0 | 4.51 |
| en-4 | 32.11 | 4 | 3 | 4 | 43.75 | 13.24 | 2.837 | 0.013 | 1.315 | 5.28 |
| en-human | 23.89 | 2 | 2 | 2 | 18.78 | 18.78 | 4.25 | 0.04 | 0 | 2.67 |
| id-3 | 31.35 | 3 | 2 | 3 | 34.33 | 5.63 | 1.68 | 0.004 | 0 | 5.56 |
| id-4 | 40.42 | 4 | 3 | 4 | 31.40 | 10.54 | 3.13 | 0.01 | 1.05 | 7.22 |
| id-dialogue | 120 | 2 | 2 | 2 | 31.17 | 31.17 | 12.847 | 6.792 | 5.667 | 13.3 |
| mix-3 | 28.25 | 3 | 2 | 3 | 40.31 | 5.41 | 1.42 | 0.03 | 0 | 5.04 |
| mix-4 | 36.3 | 4 | 3 | 4 | 42.38 | 11.52 | 2.825 | 0.013 | 1.269 | 6.12 |
| mix-human | 25.87 | 2 | 2 | 2 | 23.97 | 23.97 | 5.858 | 0.091 | 0 | 2.89 |
| ES2004a | 1049.35 | 4 | 5 | 4 | 20.57 | 20.11 | 113.759 | 40.285 | 31.698 | 133.37 |
| IS1009a | 838.83 | 4 | 8 | 4 | 27.47 | 21.00 | 60.235 | 44.096 | 41.775 | 106.19 |
| EN2002c | 180 | 3 | 3 | 3 | 23.28 | 23.28 | 6.841 | 5.54 | 10.754 | 17.56 |
| mixed-room | 300 | 5 | 6 | 6 | 27.82 | 27.82 | 19.601 | 12.296 | 18.336 | 31.36 |

Dua rapat AMI panjang kini menghasilkan empat label masing-masing. Pada mixed-room ada satu
label tambahan selama 1,957 detik. Bukti akustik lemah untuk menyatukannya dengan orang lain.
Jangan menghapus peserta hanya karena gilirannya singkat. Jumlah tepat juga belum menjamin
setiap kata atau bagian tumpang tindih mendapat label yang tepat.

### Acuan dan cara mengulang

1. Jalankan langkah AMI di atas. Acuan rapat manusia berbahasa Inggris berasal dari RTTM independen.
2. Pasang espeakng-loader 0.2.4 dan FFmpeg pada lingkungan evaluasi. Enam MP3 sintetis memakai
   tiga atau empat varian suara berbeda dari m3, f3, croak dan whisperf. Orang yang kembali
   tetap memakai varian yang sama saat berganti bahasa. Skenario empat suara memuat dua
   tumpang tindih 400 ms. JSON mencatat teks, suara, bahasa dan batas dalam sampel 16 kHz.
   RTTM memakai interval hasil perakitan setelah pemangkasan energi. Jeda di tengah kalimat
   termasuk dalam interval. Ketepatan jumlah untuk enam contoh ini 6/6, DER gabungan 9,05%.
3. Untuk suara manusia bergantian, siapkan arsip test dan TSV [Google FLEURS](https://huggingface.co/datasets/google/fleurs)
   sebagai id_id.tar.gz, en_us.tar.gz, id_id.tsv, en_us.tsv di direktori FLEURS.
   Dua sumber berlainan dengan penanda gender berbeda bergantian. Batas didapat dari perakitan.
   Kedua skenario ini memakai ulang satu sumber Inggris. Rekaman bilingual manusia adalah
   gabungan klip baca, sehingga percakapan spontan dua bahasa masih perlu diuji.
4. Untuk percakapan Indonesia gunakan [DataHive AI, Indonesian Conversations Sample, id_000006](https://huggingface.co/datasets/datahiveai/indonesian-conversations-sample/blob/6f3f30374c487b558436a9ba72597f102a1b277a/preview/id_000006.mp3)
   ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Potong 120 detik pertama,
   hitung aktivitas per kanal setiap 20 ms dan uji hasil mono. Ini acuan perkiraan yang
   peka terhadap kebocoran kanal. mixed-room menyambung dialog ini dengan 180 detik EN2002c
   untuk menguji perubahan ruang dengan lima suara. Kedua sumber ikut dinilai sendiri.

```sh
export PYTHONPATH=apps/api OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python eval/asr/speaker_fixtures.py "$TMPDIR" --fleurs "$FLEURS" --dialogue "$DATAHIVE" --ami "$TMPDIR"
for name in id-3 id-4 en-3 en-4 mix-3 mix-4 en-human mix-human id-dialogue; do
  ffmpeg -v error -threads 1 -i "$TMPDIR/$name.mp3" -ar 16000 -ac 1 "$TMPDIR/$name.wav"
  python eval/asr/speakers.py "$DIARIZATION_MODEL_DIR" "$TMPDIR/$name.wav"
done
python eval/asr/speakers.py "$DIARIZATION_MODEL_DIR" "$TMPDIR/mixed-room.wav"
```

### Hasil setelah transkripsi Whisper Small int8

Gunakan variabel ASR_MODEL yang menunjuk ke model lokal dan tambahkan opsi
`--asr id`, `--asr en` atau `--asr mixed` saat memanggil speakers.py dengan WAV penuh.
Tabel berikut menilai waktu segmen yang benar-benar menerima label. Bagian yang hilang
saat ASR dan segmen ambigu tanpa label ikut dihitung sebagai ucapan terlewat.

| Rekaman | Segmen berlabel | Bahasa keluaran | Jumlah terdeteksi | DER % | Waktu detik |
| --- | ---: | --- | ---: | ---: | ---: |
| en-3 | 6/6 | en | 3 | 5.80 | 11.44 |
| id-3 | 6/7 | id | 3 | 6.07 | 16.46 |
| mix-3 | 8/8 | en | 3 | 10.22 | 61.38 |
| mix-human | 8/9 | en, id | 2 | 27.69 | 48.32 |
| id-dialogue | 29/36 | id | 2 | 77.30 | 33.47 |

Pada mix-3 bahasa Indonesia tidak terdeteksi oleh Whisper. Dialog Indonesia kehilangan
51,72 detik ucapan berlabel dibanding perkiraan dari kanal sumber. Evaluasi ini tidak menilai
ejaan transkrip atau kebenaran isi ringkasan. Periksa dulu cakupan waktu ASR, percakapan alami
bilingual dan ucapan bersamaan sebelum mengaktifkan fitur. Belum ada uji rilis di ponsel.
