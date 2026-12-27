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
Tiga contoh bahasa Inggris belum mewakili rapat Indonesia, mikrofon jauh atau campuran bahasa.
