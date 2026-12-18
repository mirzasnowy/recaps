# ADR 001: Mesin ASR

- Status: diterima sebagai baseline; pilihan final menunggu Spike S1
- Tanggal: 2026-12-19

## Konteks

Transkripsi bahasa Indonesia, Inggris, dan campurannya adalah inti
produk. Batch (upload) dan real-time punya kebutuhan berbeda:
akurasi untuk batch, latency + CPU untuk streaming. Ketersediaan dan
kualitas model streaming untuk bahasa Indonesia tidak boleh diasumsikan.

## Keputusan

Baseline batch: faster-whisper (model `small` dulu, int8, CPU) di
balik antarmuka `AsrEngine`. Jalur ONNX (sherpa-onnx, Whisper ONNX)
dibandingkan lewat Spike S1 (brief 9.3) sebelum mesin final dipilih.
Real-time mulai dari strategi B (Whisper + Silero VAD, pseudo-streaming),
pindah/tambah strategi A (streaming asli) hanya bila hasil ukur S2
mengharuskan. Pemetaan bahasa awal: auto=None, id='id', en='en',
mixed='id' (hipotesis yang dibuktikan/dibantah S1).

## Alasan

faster-whisper mudah dipakai dan akurat sebagai baseline; antarmuka
satu pintu membuat perbandingan dan penggantian murah. Memulai dari
strategi B memakai ulang mesin batch + VAD.

## Konsekuensi

WER/RTF/memori tiap kandidat wajib tertulis di
docs/engineering-notes.md; aturan keputusan WER campuran terbaik
selama RTF batch < 0.5. Diarization tidak dikerjakan di MVP
(kolom speaker NULL).

## Alternatif yang ditolak

- Langsung streaming asli tanpa ukur: risiko model Indonesia tidak ada/buruk.
- API ASR berbayar sebagai satu-satunya jalur: biaya + data keluar;
  boleh dipertimbangkan ulang dengan ADR baru.
- MediaRecorder untuk streaming: potongan webm tidak bisa didekode sendiri.
