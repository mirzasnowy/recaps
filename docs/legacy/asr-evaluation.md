# ASR, RAG dan kapasitas

Browser memakai Whisper Tiny ONNX [kode](../../apps/web/src/lib/browser-whisper.ts). Server [faster-whisper CPU int8](../../apps/api/app/services/asr/engines.py) default `ASR_MODEL=small`, overlay Tencent memilih tiny satu thread. Oracle mulai dengan kandidat tiny/base/small dan pilih hasil yang lulus. ASR live mendeteksi ucapan lalu decode per potongan. ASR upload berjalan di worker. Kedua proses dapat memuat model masing-masing. Uji cold/warm dan persaingan sumber daya. Hasil offline browser sintetis terdahulu membuktikan jalur berjalan, WER Bahasa Indonesia dan ARM nyata belum terukur.

## Bukti lokal terbatas

Satu WAV sintetis Inggris (18 kata, 7,263 detik) pada laptop, faster-whisper base CPU int8. Decode pertama 4,286 detik (RTF 0,590), ulangan 1,979 dan 1,955 detik (RTF 0,272 dan 0,269). WER 0 pada klip tunggal. Pengujian offline Whisper Tiny di browser berhasil untuk file dan rekaman WebM. Hasil ini belum mewakili Bahasa Indonesia, percakapan campuran, live, kapasitas Oracle atau kualitas produksi.

Untuk HTTP [k6](../../eval/load/k6.js), tetapkan `BASE` dan `SESSION_COOKIE` sesi uji sementara melalui environment privat. Jalankan `k6 run eval/load/k6.js` hanya pada staging yang disetujui. Token extension tidak memiliki akses baca umum.

## Evaluasi yang bisa diulang

Pakai rekaman sintetis atau peserta yang telah memberi izin untuk evaluasi, tanpa rapat pelanggan atau data pribadi. Simpan audio, gold dan prediksi di direktori privat di luar Git. Mulai dengan ≥10 klip 1–3 menit, empat Indonesia, tiga Inggris, tiga campuran, lalu tambahkan gangguan dan variasi penutur. Bekukan manifest dan anotasi sebelum tes. Untuk setiap engine rekam konfigurasi, durasi decode, peak RSS, first/final latency dan total wall time. WER dihitung dengan normalisasi yang sama. Di root repo dengan dependency dev:

```bash
uv run --project apps/api --extra dev python eval/asr/wer.py /private/eval/clips.csv --json /private/eval/wer.json
uv run --project apps/api --extra dev python eval/rag/evaluate.py /private/eval/questions.jsonl /private/eval/results.jsonl --json /private/eval/rag.json
```

Manifest ASR berisi name,category,duration_sec,ref,hyp,process_sec. RTF = process_sec/duration_sec. [WER](../../eval/asr/wer.py), [RAG](../../eval/rag/evaluate.py) dan [contoh](../../eval/rag/questions.example.jsonl). Isi hasil QA dengan blok retrieval, jawaban, kutipan dan skor manusia. Sertakan pertanyaan tak terjawab, dokumen salah dan kutipan yang tampak benar. Nilai ringkasan untuk keputusan, owner, due date dan klaim tanpa dukungan. Laporkan hit@3/6, citation validity, refusal dan false refusal per bahasa.

Gunakan [live harness](../../eval/load/live_client.py) hanya di staging dengan token disposable yang diberikan melalui kanal privat (argumen proses terlihat oleh operator host). Berikan `--base`, `--token`, `--wav` mono 16k s16le, `--clients 1`, dan `--json`. Naikkan ke 2 klien hanya setelah pengukuran pertama lulus, ulang dengan batch aktif. Laporkan p50/p95 dari akhir ucapan ke event final; bila harness versi ini hanya memberi waktu dari awal/akhir stream, catat itu dan instrumentasi timestamp utterance sebelum menyebutnya latency final. Catat error/OOM, backlog, RSS, waktu tunggu dan jumlah sesi stabil.

## Usulan ambang closed beta

WER ≤25% Indonesia/Inggris, ≤35% campuran, batch RTF ≤0,8 untuk 1 job, live p95 ≤3 detik setelah akhir ucapan pada satu sesi, tanpa crash bersama satu job batch. Pada corpus awal target hit@6 ≥0,85, validitas kutipan ≥0,90, refusal benar ≥0,90 dan false refusal ≤0,10. Tidak ada klaim keputusan pada kasus kritis tanpa bukti. Usulan target harus dikalibrasi terhadap data staging; simpan hasil mentah secara privat. Biaya per jam = (biaya compute yang dialokasikan + object storage/egress + ASR/LLM billed) / jam audio; catat biaya LLM dan STT terpisah.

OCI Speech hanya setelah eksperimen trial disetujui. Jalankan fixture dan kebijakan retensi yang sama, catat bahasa yang didukung, input yang keluar dari VM, latensi antrean dan sampai final, WER, biaya per jam dari metrik billing, dan failure mode. Pakai default eksternal hanya setelah hasil lebih baik untuk kebutuhan beta, consent/retensi aman, anggaran nyata terbukti dan pemilik menyetujui.
