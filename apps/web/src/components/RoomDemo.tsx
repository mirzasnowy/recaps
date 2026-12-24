'use client';
import React from 'react';
import {
  ArrowUp,
  ArrowUpRight,
  AudioLines,
  Check,
  ChevronDown,
  FileText,
  ListChecks,
  LockKeyhole,
  MessagesSquare,
  Search,
  TextQuote,
  Users,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { MeetingSurface, Utterance, Exchange, Evidence } from './MeetingSurface';
import { Friend } from './Cast';
import { downloadBlob } from '@/lib/api';

import example from '@/lib/proposal.json';
const { speakers, lines, summary } = example;
const questions = [
  {
    q: 'Masih cukup anggarannya?',
    a: 'Masih ada Rp5 juta. Usulan tim Rp45 juta, sedangkan batas klien Rp50 juta.',
    cite: 'Penawaran.pdf · hlm. 2',
    quote: '“' + example.quote + '”',
    match: /anggaran|sisa|cukup|biaya|juta|dana|harga|total/i,
  },
  {
    q: 'Kapan dikirim?',
    a: 'Hari Jumat. Lila yang akan mengirim proposal ke klien.',
    cite: 'Transkrip · 12:51',
    quote: '“' + lines[3] + '”',
    match: /kapan|jumat|tenggat|tanggal|jadwal|deadline/i,
  },
  {
    q: 'Siapa yang bertugas?',
    a: 'Oka mengecek anggaran dan Lila mengirim proposal ke klien.',
    cite: 'Transkrip · 12:48–12:51',
    quote: '“' + lines[2] + '” “' + lines[3] + '”',
    match: /siapa|tugas|kirim|pelaksana|tanggung jawab|langkah/i,
  },
];
const views = [
  { label: 'Rapat', icon: Users },
  { label: 'Transkrip', icon: TextQuote },
  { label: 'Tanya AI', icon: MessagesSquare },
  { label: 'Catatan', icon: ListChecks },
  { label: 'Referensi', icon: FileText },
  { label: 'Privat', icon: LockKeyhole },
];
const tasks = example.tasks.map((item) => item.owner + ' · ' + item.task);

function Answer({ idx, question }: { idx: number; question: string }) {
  const answer = questions[idx];
  return (
    <Exchange question={question}>
      {answer ? (
        <>
          <p>
            {answer.a.split(' ').map((word, i) => (
              <span key={i} style={{ animationDelay: i * 38 + 'ms' }}>
                {word}{' '}
              </span>
            ))}
          </p>
          <Evidence label={answer.cite} quote={answer.quote} />
        </>
      ) : (
        <p>Informasi itu belum ada di contoh ini. Coba tanyakan anggaran, jadwal, atau tugas tim.</p>
      )}
    </Exchange>
  );
}

export function RoomDemo() {
  const [done, setDone] = React.useState(tasks.map(() => false));
  function toggleTask(index: number) {
    setDone((current) => current.map((value, i) => (index === i ? !value : value)));
  }
  const [view, setView] = React.useState(0);
  const [person, pick] = React.useState<number | null>(null);
  const [draft, setDraft] = React.useState('');
  const [question, setQuestion] = React.useState(questions[0].q);
  const [index, setIndex] = React.useState(0);
  const [source, setSource] = React.useState('Mikrofon');
  const [search, setSearch] = React.useState('');
  const [reference, setReference] = React.useState(false);
  const [awake, wake] = React.useState(false);
  const frame = React.useRef<HTMLElement>(null);
  const questionInput = React.useRef<HTMLInputElement>(null);
  const tabs = React.useRef<HTMLDivElement>(null);
  const [count, asked] = React.useState(0);
  React.useEffect(() => {
    const el = frame.current;
    if (!el || !('IntersectionObserver' in window)) {
      wake(true);
      return;
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          wake(true);
          observer.disconnect();
        }
      },
      { threshold: 0.12 },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  function choose(v: number) {
    setView(v);
    const bar = tabs.current;
    const button = bar?.children[v] as HTMLButtonElement | undefined;
    if (bar && button && bar.scrollWidth > bar.clientWidth)
      bar.scrollLeft = button.offsetLeft - (bar.clientWidth - button.offsetWidth) / 2;
  }
  function ask(text: string) {
    if (!text.trim()) return;
    setIndex(questions.findIndex((item) => item.match.test(text)));
    setQuestion(text.trim());
    asked((n) => n + 1);
    setDraft('');
    choose(2);
  }
  function jump(i: number | null) {
    pick(i);
    setSearch('');
    choose(1);
  }
  const messages = lines.map((line, i) => (
    <Utterance
      key={i}
      speaker={speakers[i]}
      index={i}
      time={Math.floor(example.times[i] / 60) + ':' + (example.times[i] % 60)}
      matched={person === i}
    >
      {line}
    </Utterance>
  ));
  return (
    <section ref={frame} className="demo-window" data-awake={awake} aria-label="Demo interaktif Recaps">
      <div className="window-top">
        <span>
          <AudioLines className="demo-audio-white" /> Demo interaktif
        </span>
        <span className="demo-name">{example.title}</span>
        <button
          className="demo-task"
          type="button"
          aria-label="Kirim proposal Lila Jumat"
          aria-pressed={done[1]}
          onClick={() => toggleTask(1)}
        >
          <span>{done[1] && <Check />}</span>
          Kirim proposal <span>· Lila, Jumat</span>
        </button>
      </div>
      <div className="demo-columns">
        <aside className="demo-rail">
          <div className="demo-tabs" ref={tabs} role="group" aria-label="Jelajahi demo">
            {views.map(({ label, icon: Icon }, i) => (
              <button
                key={label}
                type="button"
                aria-pressed={view === i}
                onClick={() => {
                  if (i === 1) pick(null);
                  choose(i);
                  if (i === 2)
                    requestAnimationFrame(() => questionInput.current?.focus({ preventScroll: true }));
                }}
              >
                <Icon />
                {label}
              </button>
            ))}
          </div>
          <div className="participants">
            <h3>Peserta contoh</h3>
            {speakers.map((p, i) => (
              <button type="button" key={p} onClick={() => jump(i)} aria-pressed={view === 1 && person === i}>
                <Friend index={i} size={34} />
                {p}
              </button>
            ))}
          </div>
        </aside>
        <div className="demo-content" data-view={view} key={view}>
          {view === 0 || view === 2 ? (
            <MeetingSurface>
              <div className="conversation">
                <h3>
                  <i className="live-dot" />
                  Transkrip langsung
                </h3>
                {messages}
                <div className="source-line">
                  <label>
                    Sumber audio
                    <select value={source} onChange={(e) => setSource(e.target.value)}>
                      {['Mikrofon', 'Tab + mikrofon', 'Unggah file'].map((label) => (
                        <option key={label}>{label}</option>
                      ))}
                    </select>
                  </label>
                  <span>{source === 'Unggah file' ? 'Proposal.m4a' : '12:51'}</span>
                </div>
              </div>
              <div className="dialogue">
                <h3>Tanya Recaps{view === 2 && <span className="with-source">Penawaran.pdf</span>}</h3>
                <div aria-live="polite">
                  <Answer key={count} idx={index} question={question} />
                </div>
                <div className="demo-ask">
                  <div className="prompt-picks">
                    {questions.map(
                      ({ q }, i) =>
                        index !== i && (
                          <button key={q} onClick={() => ask(q)}>
                            {q}
                          </button>
                        ),
                    )}
                  </div>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      ask(draft);
                    }}
                  >
                    <input
                      ref={questionInput}
                      placeholder="Tanya soal rapat ini…"
                      value={draft}
                      aria-label="Pertanyaan contoh"
                      maxLength={200}
                      onChange={(e) => setDraft(e.target.value)}
                    />
                    <button type="submit" aria-label="Kirim pertanyaan contoh" disabled={!draft.trim()}>
                      <ArrowUp />
                    </button>
                  </form>
                </div>
              </div>
            </MeetingSurface>
          ) : view === 1 ? (
            <div className="reading-demo">
              <h3>Transkrip</h3>
              <label className="demo-search">
                <Search />
                <input
                  type="search"
                  aria-label="Cari di contoh transkrip"
                  placeholder="Cari pembicara atau kata"
                  value={search}
                  onChange={(e) => {
                    pick(null);
                    setSearch(e.target.value);
                  }}
                />
              </label>
              {person !== null && (
                <button className="demo-text" onClick={() => jump(null)}>
                  Semua peserta <X />
                </button>
              )}
              {!lines.some((line, i) =>
                (speakers[i] + ' ' + line).toLowerCase().includes(search.toLowerCase()),
              ) && <p>Tidak ditemukan.</p>}
              {messages.filter(
                (_, i) =>
                  (person === null || person === i) &&
                  (speakers[i] + ' ' + lines[i]).toLowerCase().includes(search.toLowerCase()),
              )}
            </div>
          ) : view === 3 ? (
            <div className="reading-demo">
              <h3>Ringkasan rapat</h3>
              <p>{summary}</p>
              <h3>Tindak lanjut · {done.filter(Boolean).length} dari 2</h3>
              <div className="checklist">
                {tasks.map((task, i) => (
                  <button type="button" key={task} aria-pressed={done[i]} onClick={() => toggleTask(i)}>
                    <span>{done[i] && <Check />}</span>
                    {task}
                  </button>
                ))}
              </div>
              <button
                className="demo-text"
                onClick={() =>
                  downloadBlob(
                    new Blob(
                      [
                        [
                          '# Proposal klien',
                          summary,
                          ...tasks.map((t, i) => '- [' + (done[i] ? 'x' : ' ') + '] ' + t),
                        ].join('\n\n'),
                      ],
                      { type: 'text/markdown;charset=utf-8' },
                    ),
                    'contoh-recaps.md',
                  )
                }
              >
                Unduh contoh Markdown <ArrowUpRight />
              </button>
            </div>
          ) : view === 4 ? (
            <div className="reading-demo">
              <h3>Referensi rapat</h3>
              <p>
                Dokumen yang sudah diindeks bisa dipakai Recaps untuk memeriksa jawaban saat rapat
                berlangsung.
              </p>
              <button
                className="ref-preview"
                aria-expanded={reference}
                onClick={() => setReference(!reference)}
              >
                <FileText /> Penawaran.pdf <ChevronDown />
              </button>
              {reference && <blockquote>{questions[0].quote}</blockquote>}
              <button className="demo-text" onClick={() => ask(questions[0].q)}>
                Cek anggaran dengan AI <ArrowUpRight />
              </button>
            </div>
          ) : (
            <div className="reading-demo">
              <Friend index={3} size={94} />
              <h3>Catatan privat</h3>
              <p>
                Rekaman dan transkrip disimpan di browser ini. Cari kutipan dan buat ringkasan lokal.
                Pengenalan suara otomatis bersifat opsional dan dapat memakai layanan eksternal.
              </p>
              <Link className="demo-text" href="/app/private">
                Buka ruang privat <ArrowUpRight />
              </Link>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
