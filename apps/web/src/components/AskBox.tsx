'use client';

import React from 'react';
import { apiFetch } from '@/lib/api';
import { streamPost } from '@/lib/sse';
import { messageForError } from '@/lib/errors';
import { Markdown, citationLabel } from '@/lib/markdown';
import type { Citation } from '@/lib/types';
import { Alert, btnPrimary, btnSecondary, inputCls } from './ui';

export const NOT_FOUND_TEXT =
  'Tidak ditemukan di rapat atau dokumenmu. Coba ubah pertanyaan atau tambah konteks.';
export const AI_WARNING = 'Jawaban AI bisa keliru. Periksa sitasi dan transkrip asli untuk hal penting.';

interface QaEntry {
  question: string;
  answer: string;
  citations: Citation[];
  qaId?: number | string;
  feedback?: 1 | -1;
  streaming: boolean;
  error?: string;
}

export default function AskBox({
  endpoint,
  mode = 'post',
  useKbDefault = true,
  showKbToggle = true,
  disabled = false,
  disabledHint,
  placeholder = 'Tanya apa saja tentang rapat ini…',
  onCitation,
}: {
  endpoint: string;
  mode?: 'post' | 'live';
  useKbDefault?: boolean;
  showKbToggle?: boolean;
  disabled?: boolean;
  disabledHint?: string;
  placeholder?: string;
  onCitation?: (c: Citation) => void;
}) {
  const [question, setQuestion] = React.useState('');
  const [useKb, setUseKb] = React.useState(useKbDefault);
  const [entries, setEntries] = React.useState<QaEntry[]>([]);
  const [busy, setBusy] = React.useState(false);
  const abortRef = React.useRef<AbortController | null>(null);
  const idRef = React.useId();

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q || busy || disabled) return;
    setQuestion('');
    setBusy(true);
    const idx = entries.length;
    setEntries((prev) => [...prev, { question: q, answer: '', citations: [], streaming: true }]);
    const patch = (fn: (en: QaEntry) => QaEntry) =>
      setEntries((prev) => prev.map((en, i) => (i === idx ? fn(en) : en)));
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      await streamPost(
        endpoint,
        { question: q, use_kb: useKb, mode },
        (event, data) => {
          if (event === 'token' && typeof data.t === 'string') {
            patch((en) => ({ ...en, answer: en.answer + (data.t as string) }));
          } else if (event === 'citations' && Array.isArray(data.items)) {
            patch((en) => ({ ...en, citations: data.items as Citation[] }));
          } else if (event === 'done') {
            patch((en) => ({ ...en, qaId: data.qa_id as number, streaming: false }));
          } else if (event === 'error') {
            patch((en) => ({
              ...en,
              streaming: false,
              error: `${String(data.message || 'Jawaban gagal dibuat.')}${data.code ? ` (kode: ${String(data.code)})` : ''}`,
            }));
          }
        },
        ctrl.signal,
      );
      patch((en) => ({ ...en, streaming: false }));
    } catch (err) {
      if (!(err instanceof DOMException && err.name === 'AbortError')) {
        patch((en) => ({ ...en, streaming: false, error: messageForError(err) }));
      } else {
        patch((en) => ({ ...en, streaming: false }));
      }
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  async function sendFeedback(entryIdx: number, value: 1 | -1) {
    const entry = entries[entryIdx];
    if (!entry?.qaId) return;
    setEntries((prev) => prev.map((en, i) => (i === entryIdx ? { ...en, feedback: value } : en)));
    try {
      await apiFetch(`/qa/${entry.qaId}/feedback`, { method: 'POST', body: { feedback: value } });
    } catch {
      setEntries((prev) => prev.map((en, i) => (i === entryIdx ? { ...en, feedback: undefined } : en)));
    }
  }

  function handleCitationRef(entry: QaEntry, ref: string) {
    const c = entry.citations.find((x) => x.ref === ref);
    if (c && onCitation) onCitation(c);
    else if (/^\d{1,2}:\d{2}/.test(ref) && onCitation) {
      const parts = ref.split(':').map(Number);
      const ms = parts.length === 3
        ? ((parts[0] * 60 + parts[1]) * 60 + parts[2]) * 1000
        : (parts[0] * 60 + parts[1]) * 1000;
      onCitation({ ref, type: 'transcript', start_ms: ms });
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-4" aria-live="polite">
        {entries.length === 0 ? (
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Contoh: “Apa yang tadi diputuskan?” atau “Kapan deadline-nya?”
          </p>
        ) : null}
        {entries.map((en, i) => {
          const notFound = en.answer.trim().startsWith('Tidak ditemukan di rapat atau dokumenmu');
          return (
            <article key={i} className="rounded-2xl border border-zinc-200 p-4 dark:border-zinc-800">
              <p className="text-sm font-medium"><span className="text-zinc-500">Kamu: </span>{en.question}</p>
              <div className="mt-2 text-sm">
                {en.answer ? (
                  notFound ? <p>{NOT_FOUND_TEXT}</p> : (
                    <Markdown text={en.answer} onCitation={(ref) => handleCitationRef(en, ref)} />
                  )
                ) : en.streaming ? (
                  <p className="text-zinc-500">Sedang berpikir…</p>
                ) : null}
                {en.streaming && en.answer ? <span aria-hidden className="animate-pulse">▍</span> : null}
              </div>
              {en.error ? <div className="mt-3"><Alert kind="error">{en.error}</Alert></div> : null}
              {en.citations.length > 0 ? (
                <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-zinc-500">Sumber:</span>
                  {en.citations.map((c) => (
                    <button key={c.ref} type="button" disabled={!onCitation}
                      onClick={() => onCitation?.(c)}
                      aria-label={`Buka sumber ${c.ref}: ${citationLabel(c)}`}
                      className="rounded-full bg-teal-50 px-2 py-1 font-medium text-teal-800 hover:bg-teal-100 disabled:cursor-default focus-visible:outline-2 focus-visible:outline-teal-600 dark:bg-teal-950 dark:text-teal-200">
                      [{c.ref}] {citationLabel(c)}
                    </button>
                  ))}
                </div>
              ) : null}
              {!en.streaming && en.qaId ? (
                <div className="mt-3 flex items-center gap-2 text-xs text-zinc-500">
                  <span>Apakah jawaban ini membantu?</span>
                  <button type="button" aria-label="Jawaban membantu" aria-pressed={en.feedback === 1}
                    onClick={() => sendFeedback(i, 1)}
                    className={`rounded-lg border px-2 py-1 text-sm focus-visible:outline-2 focus-visible:outline-teal-600 ${en.feedback === 1 ? 'border-teal-600 bg-teal-50 dark:bg-teal-950' : 'border-zinc-300 dark:border-zinc-600'}`}>
                    👍
                  </button>
                  <button type="button" aria-label="Jawaban tidak membantu" aria-pressed={en.feedback === -1}
                    onClick={() => sendFeedback(i, -1)}
                    className={`rounded-lg border px-2 py-1 text-sm focus-visible:outline-2 focus-visible:outline-teal-600 ${en.feedback === -1 ? 'border-teal-600 bg-teal-50 dark:bg-teal-950' : 'border-zinc-300 dark:border-zinc-600'}`}>
                    👎
                  </button>
                  {en.feedback ? <span>Terima kasih atas masukannya.</span> : null}
                </div>
              ) : null}
            </article>
          );
        })}
      </div>

      <form onSubmit={ask} className="space-y-3">
        <div>
          <label htmlFor={`${idRef}-q`} className="mb-1.5 block text-sm font-medium">Pertanyaan</label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input id={`${idRef}-q`} className={inputCls} value={question}
              onChange={(e) => setQuestion(e.target.value)} placeholder={placeholder}
              disabled={disabled} autoComplete="off" />
            {busy ? (
              <button type="button" className={btnSecondary} onClick={() => abortRef.current?.abort()}>
                Berhenti
              </button>
            ) : (
              <button type="submit" className={btnPrimary} disabled={disabled || !question.trim()}>
                Tanya
              </button>
            )}
          </div>
        </div>
        {showKbToggle ? (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={useKb} onChange={(e) => setUseKb(e.target.checked)}
              className="h-4 w-4 accent-teal-700" />
            Pakai knowledge base saya
          </label>
        ) : null}
        {disabled && disabledHint ? <p className="text-sm text-zinc-500">{disabledHint}</p> : null}
        <p className="text-xs text-zinc-500 dark:text-zinc-400">{AI_WARNING}</p>
      </form>
    </div>
  );
}
