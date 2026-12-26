# ASR, RAG dan kapasitas

Browser memakai Whisper Tiny ONNX [kode](../../apps/web/src/lib/browser-whisper.ts). Server [faster-whisper CPU int8](../../apps/api/app/services/asr/engines.py) default `ASR_MODEL=small`, overlay Tencent memilih tiny satu thread. Oracle mulai dengan kandidat tiny/base/small dan pilih hasil yang lulus. ASR live mendeteksi ucapan lalu decode per potongan. ASR upload berjalan di worker. Kedua proses dapat memuat model masing-masing. Uji cold/warm dan persaingan sumber daya. Hasil offline browser sintetis terdahulu membuktikan jalur berjalan, [pengukuran ARM di CI](handover.md#prioritas-asr) memakai audio sintetis. Validasi peserta di host target masih terbuka.

## Hasil lokal 26 Desember 2026 WIB

- `e5fd3bd` menyertakan [fixture eSpeak NG](../../eval/asr/synthetic.py), 145 kata/menit, PCM 16 kHz, faster-whisper base CPU int8 di laptop. Empat klip per kelompok. ID 20 galat/55 kata, WER 36,36%, RTF 0,157. EN 12/59, 20,34%, 0,138. Campuran 13/41, 31,71%, 0,474. Indonesia gagal target dan satu klip campuran RTF 1,283. Ini suara sintetis satu konfigurasi.
- [Preview loopback](../../eval/load/preview_live.py) memakai WAV sintetis Inggris 7,263 detik, tiga pengulangan per klien, tanda akhir ucapan ffmpeg silencedetect −34 dB. Waktu hingga pesan final diterima klien, termasuk segmentasi. Satu live + satu batch menghasilkan 9 final p50/p95 1.404/1.563 ms. Dua live + satu batch 18 final 2.171,5/2.310 ms. Kedua batch selesai dalam 0,987 dan 1,231 detik, hanya tumpang tindih di awal. Ini belum uji beban berkelanjutan. Metrik bawaan live_final_latency di stream hanya mengukur waktu ASR hingga sebelum penyimpanan dan kirim.
- `722b104` [protokol](../../eval/rag/protocol.md) dan [baseline](../../apps/api/tests/test_rag_benchmark.py), SQLite lokal, hashing-384 dan fallback ekstraktif. 42 soal, 24 memiliki bukti, 18 negatif. Hit dan recall @3/@6 0,8333, CI Wilson hit@3 0,6415–0,9332. Precision @3/@6 0,2778/0,1389. MRR dan context precision 0,7222, nDCG@3 0,7026. Kutipan valid secara literal 19/34, penolakan benar 15/18, salah menolak 3/24. Sebelum penyaringan tambahan pada fixture sama, 19/62 dan 8/18. Klaim berlabel didukung 19/25, recall makro 0,7292. Outcome benar ID 12/14, EN 12/14, campuran 10/14. p50/p95 4,01/6,50 ms untuk ask_stream lokal, nol panggilan LLM berbayar. Tidak ada penilaian semantik independen, benchmark provider atau biaya total per jam.
- `e9de4ef` [regresi](../../apps/api/tests/test_correction_eval.py) mencakup tujuh teks sintetis. WER 0,375 asli, 0,125 jika semua usulan diterapkan, 0 setelah keputusan simulasi dengan kunci jawaban. Dua dari enam usulan salah. Jangan otomatis menerima. Enam ringkasan ekstraktif mempertahankan kalimat sumber. Deteksi tugas awal 2 TP, 1 FP, 1 FN, sesudah filter negasi dan frasa Inggris 3 TP, 0 FP, 0 FN. Set pengembangan sangat kecil. Belum ada tingkat penerimaan pengguna.

## Bukti lokal terdahulu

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
