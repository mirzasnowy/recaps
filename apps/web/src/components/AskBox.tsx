'use client';

import React from 'react';
import { apiFetch } from '@/lib/api';
import { streamPost } from '@/lib/sse';
import { messageForError } from '@/lib/errors';
import { Markdown, citationLabel } from '@/lib/markdown';
import type { Citation } from '@/lib/types';
import { Alert, Toggle } from './ui';
import { useDeviceAI } from './DeviceAI';
import { accountAiRequest, useAiSettings } from '@/lib/account-ai';
import { ArrowUp, Square, ThumbsUp, ThumbsDown, BookOpen } from 'lucide-react';
import { Exchange, Evidence } from './MeetingSurface';
import { Mark } from './chrome';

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
  model?: string;
  source?: string;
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
  const { account } = useDeviceAI();
  const ai = useAiSettings(account);
  const [question, setQuestion] = React.useState('');
  const [useKb, setUseKb] = React.useState(useKbDefault);
  const [entries, setEntries] = React.useState<QaEntry[]>([]);
  const [busy, setBusy] = React.useState(false);
  const abortRef = React.useRef<AbortController | null>(null);
  const idRef = React.useId();

  const [source, setSource] = React.useState<Citation | null>(null);
  React.useEffect(() => () => abortRef.current?.abort(), []);
  function cite(c: Citation) {
    if (c.filename || c.type === 'document' || !onCitation) {
      setSource(c);
      return;
    }
    onCitation(c);
  }
  async function ask(e: React.FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q || busy || disabled) return;
    setQuestion('');
    setSource(null);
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
            patch((en) => ({ ...en, qaId: data.qa_id as number, streaming: false,
              model: typeof data.model === 'string' ? data.model : undefined,
              source: typeof data.source === 'string' ? data.source : undefined,
            }));
          } else if (event === 'error') {
            patch((en) => ({
              ...en,
              streaming: false,
              error: `${String(data.message || 'Jawaban gagal dibuat.')}${data.code ? ` (kode: ${String(data.code)})` : ''}`,
            }));
          }
        },
        ctrl.signal,
        await accountAiRequest(account, ai.data?.connection),
      );
      patch((en) => ({ ...en, streaming: false }));
    } catch (err) {
      if (!(err instanceof DOMException && err.name === 'AbortError')) {
        patch((en) => ({ ...en, streaming: false, error: messageForError(err) }));
        setQuestion((current) => current || q);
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
    if (c) cite(c);
    else if (/^\d{1,2}:\d{2}/.test(ref) && onCitation) {
      const parts = ref.split(':').map(Number);
      const ms =
        parts.length === 3
          ? ((parts[0] * 60 + parts[1]) * 60 + parts[2]) * 1000
          : (parts[0] * 60 + parts[1]) * 1000;
      onCitation({ ref, type: 'transcript', start_ms: ms });
    }
  }

  const samples =
    endpoint === '/ask'
      ? ['Apa inti dokumen ini?', 'Apa saja batasannya?']
      : ['Apa yang diputuskan?', 'Apa langkah berikutnya?'];
  return (
    <div className="stack ask">
      {!entries.length && (
        <div className="suggestions">
          {samples.map((q) => (
            <button
              type="button"
              key={q}
              disabled={disabled}
              onClick={() => {
                setQuestion(q);
                document.getElementById(idRef)?.focus();
              }}
            >
              {q}
            </button>
          ))}
        </div>
      )}
      <form onSubmit={ask}>
        <div className="composer" data-busy={busy}>
          <input
            aria-label="Pertanyaan"
            id={idRef}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={placeholder}
            disabled={disabled}
            autoComplete="off"
          />
          {busy ? (
            <button
              type="button"
              aria-label="Berhenti"
              className="icon-button primary"
              onClick={() => abortRef.current?.abort()}
            >
              <Square />
            </button>
          ) : (
            <button
              type="submit"
              aria-label="Tanya"
              className="icon-button primary"
              disabled={disabled || !question.trim()}
            >
              <ArrowUp />
            </button>
          )}
        </div>
        {showKbToggle && (
          <Toggle
            id={idRef + '-kb'}
            label="Gunakan dokumen referensi"
            checked={useKb}
            onChange={setUseKb}
            disabled={busy || disabled}
          />
        )}
        {disabled && <p className="hint">{disabledHint}</p>}
        <p className="hint">{AI_WARNING}</p>
      </form>
      {source && (
        <Alert>
          <div className="row">
            <BookOpen size={18} />
            {citationLabel(source)}
            <button className="underline" onClick={() => setSource(null)}>
              Tutup
            </button>
          </div>
        </Alert>
      )}
      <div aria-live="polite" className="stack answers">
        {entries.map((en, i) => (
          <article key={i} style={{ order: -i }}>
            <Exchange question={en.question}>
              {en.answer ? (
                en.answer.trim().startsWith('Tidak ditemukan di rapat atau dokumenmu') ? (
                  <p>{NOT_FOUND_TEXT}</p>
                ) : (
                  <Markdown text={en.answer} onCitation={(ref) => handleCitationRef(en, ref)} />
                )
              ) : en.streaming ? (
                <p className="listening row muted">
                  <Mark size={20} />
                  Mencari jawaban…
                </p>
              ) : null}
              {en.model === 'extractive-fallback' && (
                <p className="hint">Jawaban ekstraktif dari sumber. Model bahasa tidak digunakan.</p>
              )}
              {en.source && en.model && <p className="hint">Model {en.model} · kunci {en.source}</p>}
              {en.error && <Alert kind="error">{en.error}</Alert>}
              {en.citations.length > 0 && (
                <div className="suggestions">
                  {en.citations
                    .filter((c) => !c.quote || c.type !== 'document')
                    .map((c) => (
                      <button key={c.ref} onClick={() => cite(c)}>
                        [{c.ref}] {citationLabel(c)}
                      </button>
                    ))}
                </div>
              )}
              {en.citations
                .filter((c) => c.quote && c.type === 'document')
                .map((c) => (
                  <Evidence key={c.ref} label={citationLabel(c)} quote={c.quote!} />
                ))}
            </Exchange>
            {!en.streaming && en.qaId && (
              <div className="row hint">
                {en.feedback ? 'Terima kasih.' : 'Jawaban ini membantu?'}
                <button
                  className="icon-button"
                  aria-label="Jawaban membantu"
                  aria-pressed={en.feedback === 1}
                  onClick={() => sendFeedback(i, 1)}
                >
                  <ThumbsUp />
                </button>
                <button
                  className="icon-button"
                  aria-label="Jawaban tidak membantu"
                  aria-pressed={en.feedback === -1}
                  onClick={() => sendFeedback(i, -1)}
                >
                  <ThumbsDown />
                </button>
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
