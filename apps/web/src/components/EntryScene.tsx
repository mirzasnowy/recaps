import { Check, Mic, Paperclip, Play } from 'lucide-react';
import { Friend } from './Cast';

const notes = {
  listen: ['Kirim proposal', 'hari Jumat!', 'Proposal klien', 'Cek anggaran', 0],
  think: ['Rapat pertama', 'jam 10 pagi', 'Diskusi tim', 'Siapkan agenda', 1],
  write: ['Cek lagi', 'catatan tim', 'Evaluasi', 'Bagi tugas', 2],
  lock: ['Hanya di', 'perangkat ini', 'Rapat privat', 'Simpan lokal', 3],
  error: ['Coba cek', 'tautannya', 'Catatan rapat', 'Kembali dulu', 3],
} as const;

export type EntryPose = keyof typeof notes;

const levels = [3, 7, 12, 6, 5, 10, 20, 29, 12, 17, 9, 4, 8, 17, 26, 21, 10, 14, 6, 7, 10, 4, 8, 3];

export function EntryScene({ pose }: { pose: EntryPose }) {
  const [first, second, title, task, friend] = notes[pose];
  return (
    <aside className="entry-scene" aria-hidden="true">
      <div className="memo">
        <i />
        {first}
        <br />
        {second}
        <svg viewBox="0 0 145 18" fill="none">
          <path
            d="M3 13Q64 1 141 8Q94 8 54 16"
            stroke="#a95326"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>
      <div className="voice-slip">
        <strong>
          <Mic size={16} />
          {title}
        </strong>
        <div>
          <Play size={15} fill="currentColor" />
          <svg viewBox="0 0 100 36" stroke="currentColor" strokeWidth="2.7" strokeLinecap="round">
            {levels.map((h, i) => (
              <path
                key={i}
                d={`M${i * 4 + 4} ${18 - h / 2}v${h}`}
                style={{ animationDelay: `${-i * 0.14}s` }}
              />
            ))}
          </svg>
          <time>12:51</time>
        </div>
      </div>
      <div className="paper-task">
        <Paperclip size={33} />
        <span>Tindak lanjut</span>
        <strong>
          <Check size={22} strokeWidth={3} />
          {task}
        </strong>
      </div>
      <div className="desk-friend" key={friend}>
        <Friend index={friend} size={204} priority />
        <svg
          viewBox="0 0 58 56"
          fill="none"
          stroke="#ffc879"
          strokeWidth="4.5"
          strokeLinecap="round"
        >
          <path d="m6 29 5-23M22 35l21-21m-9 35 17-1" />
        </svg>
      </div>
    </aside>
  );
}
