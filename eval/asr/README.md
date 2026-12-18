# Evaluasi ASR (Spike S1)

Mengukur WER + RTF kandidat mesin ASR sebelum memilih mesin final
(brief teknis 9.3). Hasil ditulis ke `docs/engineering-notes.md`;
keputusan ke ADR 001. **Belum ada angka terukur** — folder ini alatnya.

## Menyiapkan data

1. Kumpulkan 10 klip 1–3 menit (dengan izin peserta): 4 Indonesia,
   3 Inggris, 3 campuran. Simpan audio di luar git (jangan commit
   rekaman rapat); referensi teks boleh di `ref/`.
2. Tulis transkrip acuan manual per klip: `ref/<nama>.txt`.
3. Jalankan kandidat ASR atas klip yang sama, simpan hipotesis:
   `hyp/<mesin>/<nama>.txt` (mis. `hyp/faster-whisper-small/rapat1.txt`).
4. Buat manifest CSV `clips.csv`:

   ```csv
   name,category,duration_sec,ref,hyp
   rapat1,id,95.2,ref/rapat1.txt,hyp/faster-whisper-small/rapat1.txt
   ```

   `category`: `id` | `en` | `mixed`. `duration_sec` untuk RTF bila
   kamu juga mencatat `process_sec` (opsional, kolom tambahan).

## Menjalankan

```bash
pip install jiwer   # atau: cd apps/api && uv run python ../../eval/asr/wer.py ...
python3 eval/asr/wer.py eval/asr/clips.csv
python3 eval/asr/wer.py eval/asr/clips.csv --json hasil.json
```

Normalizer sama untuk acuan dan hipotesis (brief 9.3): huruf kecil,
buang tanda baca, rapikan spasi. Aturan keputusan: WER terbaik di
kategori campuran, selama RTF batch di server target < 0.5.
