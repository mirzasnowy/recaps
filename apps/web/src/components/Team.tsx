import { Plus } from 'lucide-react';
import { Friend } from './Cast';
import { Wave } from './Voice';

const examples = [
  {
    kind: 'Wawancara',
    speaker: 'Mira',
    title: 'Cari kutipan asli',
    detail: 'Temukan ucapan narasumber lewat kata kunci dan penanda waktu di transkrip.',
    question: 'Apa alasan pelanggan memilih produk kita?',
  },
  {
    kind: 'Kuliah',
    speaker: 'Bima',
    title: 'Cek materi kuliah',
    detail: 'Bandingkan penjelasan dosen dengan modul yang kamu unggah.',
    question: 'Teori apa di modul yang menjelaskan contoh tadi?',
  },
  {
    kind: 'Rapat klien',
    speaker: 'Oka',
    title: 'Periksa anggaran',
    detail: 'Cocokkan angka yang baru disebut dengan batas di dokumen penawaran.',
    question: 'Kalau biayanya naik 10%, apa masih masuk anggaran?',
  },
  {
    kind: 'Evaluasi tim',
    speaker: 'Lila',
    title: 'Bagi tugas tim',
    detail: 'Lihat siapa yang menyanggupi tiap tugas dan tandai yang sudah selesai.',
    question: 'Tugas mana yang belum punya penanggung jawab?',
  },
];

export function Team() {
  return (
    <div className="crew">
      {examples.map(({ kind, speaker, title, detail, question }, i) => (
        <article key={kind}>
          <div className="case-sheet">
            <div className="crew-art">
              <Wave />
              <Friend index={i} size={175} />
            </div>
            <div className="crew-head">
              {kind} <span>bersama {speaker}</span>
            </div>
            <h3>{title}</h3>
            <p>{detail}</p>
            <details>
              <summary>
                Contoh pertanyaan <Plus />
              </summary>
              <p>“{question}”</p>
            </details>
          </div>
        </article>
      ))}
    </div>
  );
}
