# Evaluasi RAG

Set uji 50–100 pertanyaan dari minimal 3 rapat, ±70% bisa dijawab dan
30% tidak ada jawabannya, bahasa Indonesia/Inggris/campuran; 20%
disisihkan sebagai data uji tertutup (brief teknis 16.3).
Format per baris JSONL: lihat `questions.example.jsonl` (contoh format,
bukan data asli). Set asli: `questions.jsonl` (jangan commit isi rapat
sensitif; simpan di luar repo bila perlu).

## Alur

1. Jalankan sistem atas tiap pertanyaan, simpan hasil ke `results.jsonl`,
   satu baris per pertanyaan:

   ```json
   {"id": "q001", "answer": "Deadline tanggal 5 [T2].", "citations": [{"ref": "T2", "start_ms": 760000, "end_ms": 790000}], "retrieved": [{"start_ms": 760000, "end_ms": 790000}], "score": 1}
   ```

   - `retrieved`: chunk transkrip top-k hasil retrieval (untuk hit@k).
   - `citations`: sitasi yang benar-benar dikirim ke pengguna.
   - `score`: nilai manual ketepatan jawaban 0 / 0.5 / 1 (opsional;
     LLM-juri hanya bila kecocokannya dengan nilai manual pada 20
     pertanyaan sudah diukur dan dilaporkan).

2. Hitung metrik:

   ```bash
   python3 eval/rag/evaluate.py eval/rag/questions.jsonl eval/rag/results.jsonl
   ```

   Keluaran: hit@3, hit@6, validitas sitasi, akurasi penolakan,
   penolakan keliru, rata-rata skor manual. Tulis hasilnya + hash
   commit ke `docs/engineering-notes.md` setiap mengubah chunking,
   prompt, model embedding, atau model LLM.

**Belum ada hasil terukur** — folder ini alat + formatnya.
