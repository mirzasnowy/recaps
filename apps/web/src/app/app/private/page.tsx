'use client';
import { RoomHeading } from '@/components/RoomHeading';
import { FileAudio, Mic, PenLine, LockKeyhole } from 'lucide-react';

import React from 'react';
import Link from 'next/link';
import { apiFetch, downloadBlob } from '@/lib/api';
import { isUnauthorized, messageForError } from '@/lib/errors';
import { formatDate, formatMs, formatTimer } from '@/lib/format';
import { Markdown } from '@/lib/markdown';
import { streamPost } from '@/lib/sse';
import {
  answerLocal,
  privateStore,
  relevantContext,
  summarizeLocal,
  type LocalAnswer,
  type LocalSummary,
  type PrivateSegment,
  type PrivateSession,
} from '@/lib/private';
import {
  Alert,
  btnDanger,
  btnPrimary,
  btnSecondary,
  cardCls,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  inputCls,
  Skeleton,
} from '@/components/ui';

/* Web Speech API belum ada di lib.dom standar semua versi TS. */
interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: SpeechResultEventLike) => void) | null;
  onerror: ((e: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}
interface SpeechResultEventLike {
  resultIndex: number;
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
}

function getSpeechRecognition(): (new () => SpeechRecognitionLike) | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition || w.webkitSpeechRecognition || null) as
    | (new () => SpeechRecognitionLike)
    | null;
}

export default function PrivatePage() {
  const [sessions, setSessions] = React.useState<PrivateSession[] | null>(null);
  const [loadError, setLoadError] = React.useState<unknown>(null);
  const [current, setCurrent] = React.useState<PrivateSession | null>(null);
  const [title, setTitle] = React.useState('');
  const [consentChecked, setConsentChecked] = React.useState(false);
  const [recording, setRecording] = React.useState(false);
  const [elapsed, setElapsed] = React.useState(0);
  const [interim, setInterim] = React.useState('');
  const [autoSpeech, setAutoSpeech] = React.useState(false);
  const [deleting, setDeleting] = React.useState<string | null>(null);
  const [starting, setStarting] = React.useState(false);
  const [speechSupported, setSpeechSupported] = React.useState<boolean | null>(null);
  const [manualText, setManualText] = React.useState('');
  const [summary, setSummary] = React.useState<LocalSummary | null>(null);
  const [question, setQuestion] = React.useState('');
  const [answerMode, setAnswerMode] = React.useState<'local' | 'cloud'>('local');
  const [localAnswer, setLocalAnswer] = React.useState<LocalAnswer | null>(null);
  const [cloudAnswer, setCloudAnswer] = React.useState('');
  const [cloudBusy, setCloudBusy] = React.useState(false);
  const [cloudConfirm, setCloudConfirm] = React.useState<PrivateSegment[] | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [confirmClear, setConfirmClear] = React.useState(false);
  const [audioBlob, setAudioBlob] = React.useState<Blob | null>(null);

  const recorderRef = React.useRef<MediaRecorder | null>(null);
  const chunksRef = React.useRef<Blob[]>([]);
  const unmounted = React.useRef(false);
  const streamRef = React.useRef<MediaStream | null>(null);
  const recognitionRef = React.useRef<SpeechRecognitionLike | null>(null);
  const startedAtRef = React.useRef(0);
  const segmentsRef = React.useRef<PrivateSegment[]>([]);
  const audioRef = React.useRef<HTMLAudioElement>(null);
  const fileRef = React.useRef<HTMLInputElement>(null);

  const refresh = React.useCallback(async () => {
    try {
      setSessions(await privateStore.list());
      setLoadError(null);
    } catch (err) {
      setLoadError(err);
    }
  }, []);

  React.useEffect(() => {
    refresh();
    setSpeechSupported(!!getSpeechRecognition());
  }, [refresh]);

  React.useEffect(() => {
    if (!recording) return;
    const t = setInterval(() => setElapsed(Math.floor((Date.now() - startedAtRef.current) / 1000)), 500);
    const beforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener('beforeunload', beforeUnload);
    return () => {
      clearInterval(t);
      window.removeEventListener('beforeunload', beforeUnload);
    };
  }, [recording]);

  React.useEffect(() => {
    unmounted.current = false;
    return () => {
      unmounted.current = true;
      if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
      streamRef.current?.getTracks().forEach((t) => t.stop());
      try {
        recognitionRef.current?.stop();
      } catch {
        /* abaikan */
      }
    };
  }, []);

  // Only the active recording owns a playback URL. Release it on every switch.
  const [playback, setPlayback] = React.useState<{ blob: Blob; url: string } | null>(null);
  React.useEffect(() => {
    if (!audioBlob) {
      setPlayback(null);
      return;
    }
    const url = URL.createObjectURL(audioBlob);
    setPlayback({ blob: audioBlob, url });
    return () => URL.revokeObjectURL(url);
  }, [audioBlob]);

  function openSession(s: PrivateSession) {
    setCurrent(s);
    setQuestion('');
    setManualText('');
    setAnswerMode('local');
    setTitle(s.title);
    segmentsRef.current = s.segments;
    setSummary(null);
    setLocalAnswer(null);
    setCloudAnswer('');
    setAudioBlob(s.audio ?? null);
  }

  async function persist(session: PrivateSession) {
    await privateStore.save(session);
    setCurrent(session);
    await refresh();
  }

  function newSession(): PrivateSession {
    return {
      id: crypto.randomUUID(),
      title: title.trim() || `Rapat privat ${new Date().toLocaleString('id-ID')}`,
      created_at: new Date().toISOString(),
      audio: null,
      segments: [],
    };
  }

  async function startRecording() {
    setError(null);
    setNotice(null);
    if (!consentChecked) {
      setError('Centang dulu konfirmasi persetujuan peserta sebelum merekam.');
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError(
        'Browser ini tidak mendukung perekaman mikrofon. Pakai Chrome atau Edge versi terbaru, atau upload file audio.',
      );
      return;
    }
    try {
      setStarting(true);
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (unmounted.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      streamRef.current = stream;
      chunksRef.current = [];
      segmentsRef.current = current && !current.audio ? current.segments : [];
      const session = current && !current.audio ? current : newSession();
      setCurrent(session);
      const recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => {
        if (e.data.size) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
        const saved: PrivateSession = {
          ...session,
          title: title.trim() || session.title,
          audio: blob,
          audio_type: blob.type,
          segments: segmentsRef.current,
        };
        setAudioBlob(blob);
        try {
          await persist(saved);
        } catch (err) {
          setError(messageForError(err));
          return;
        }
        setNotice('Rekaman tersimpan di browser ini.');
        setConsentChecked(false);
      };
      recorderRef.current = recorder;
      startedAtRef.current = Date.now();
      setElapsed(0);
      recorder.start(1000);
      setRecording(true);
      setAudioBlob(null);
      setSummary(null);
      setCloudAnswer('');
      setLocalAnswer(null);

      const SR = autoSpeech ? getSpeechRecognition() : null;
      if (SR) {
        const rec = new SR();
        rec.lang = 'id-ID';
        rec.continuous = true;
        rec.interimResults = true;
        rec.onresult = (e) => {
          let interimText = '';
          for (let i = e.resultIndex; i < e.results.length; i++) {
            const r = e.results[i];
            const text = r[0].transcript.trim();
            if (!text) continue;
            if (r.isFinal) {
              const now = Date.now() - startedAtRef.current;
              segmentsRef.current = [
                ...segmentsRef.current,
                { start_ms: Math.max(0, now - 4000), end_ms: now, text },
              ];
              setCurrent((prev) => (prev ? { ...prev, segments: segmentsRef.current } : prev));
            } else {
              interimText += text;
            }
          }
          setInterim(interimText);
        };
        rec.onerror = (e) => {
          if (e.error && e.error !== 'no-speech' && e.error !== 'aborted') {
            setWarningSpeech();
          }
        };
        rec.onend = () => {
          // Chrome menghentikan recognition setelah jeda; nyalakan lagi selagi merekam.
          if (!unmounted.current && recorderRef.current?.state === 'recording') {
            try {
              rec.start();
            } catch {
              /* abaikan */
            }
          }
        };
        recognitionRef.current = rec;
        try {
          rec.start();
        } catch {
          setWarningSpeech();
        }
      }
    } catch (err) {
      stopRecording();
      if (err instanceof DOMException && err.name === 'NotAllowedError') {
        setError('Izin mikrofon ditolak. Izinkan akses mikrofon untuk merekam, lalu coba lagi.');
      } else {
        setError(messageForError(err));
      }
    } finally {
      setStarting(false);
    }
  }

  function setWarningSpeech() {
    setNotice(
      'Transkripsi otomatis di browser berhenti. Rekaman audio tetap berjalan; kamu bisa menulis atau mengedit transkrip manual setelah selesai.',
    );
  }

  function stopRecording() {
    try {
      recognitionRef.current?.stop();
    } catch {
      /* abaikan */
    }
    recognitionRef.current = null;
    setInterim('');
    if (recorderRef.current?.state !== 'inactive') recorderRef.current?.stop();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setRecording(false);
  }

  async function uploadAudio(file: File) {
    setError(null);
    const supported = file.type
      ? /^(audio\/|video\/(mp4|webm)$)/i.test(file.type)
      : /\.(mp3|m4a|wav|mp4|webm)$/i.test(file.name);
    if (!supported || !file.size) {
      setError('Pilih rekaman audio atau video MP4 atau WebM yang berisi suara.');
      return;
    }
    const session: PrivateSession = {
      ...newSession(),
      title: title.trim() || file.name.replace(/\.[^.]+$/, ''),
      audio: file,
      audio_type: file.type,
      segments: [],
    };
    segmentsRef.current = [];
    await persist(session);
    setAudioBlob(file);
    setSummary(null);
    setLocalAnswer(null);
    setCloudAnswer('');
    setNotice(
      'File tersimpan di perangkat ini. Transkripsi otomatis hanya berjalan saat merekam langsung; untuk file upload, tulis atau tempel transkrip manual di bawah.',
    );
    if (fileRef.current) fileRef.current.value = '';
  }

  async function saveSegments(segments: PrivateSegment[]) {
    if (!current) return;
    segmentsRef.current = segments;
    await persist({ ...current, title: title.trim() || current.title, segments });
  }

  async function addManualSegment() {
    if (!current || !manualText.trim()) return;
    const last = current.segments[current.segments.length - 1];
    const start = last ? last.end_ms : 0;
    await saveSegments([
      ...current.segments,
      { start_ms: start, end_ms: start + 5000, text: manualText.trim() },
    ]);
    setManualText('');
  }

  function makeSummary() {
    if (!current) return;
    setSummary(summarizeLocal(current.segments));
  }

  async function ask() {
    if (!current || !question.trim()) return;
    setError(null);
    setLocalAnswer(null);
    setCloudAnswer('');
    if (answerMode === 'local') {
      setLocalAnswer(answerLocal(question, current.segments));
      return;
    }
    // Jawab AI cloud: hanya potongan teks relevan, setelah konfirmasi eksplisit.
    setCloudConfirm(relevantContext(question, current.segments));
  }

  async function askCloud(context: PrivateSegment[]) {
    setCloudConfirm(null);
    setCloudBusy(true);
    setCloudAnswer('');
    try {
      try {
        await apiFetch('/me');
      } catch (err) {
        if (isUnauthorized(err)) {
          setError(
            'Jawab AI cloud butuh login. Masuk dulu, lalu kembali ke halaman ini — data privatmu tetap di perangkat ini.',
          );
          return;
        }
        throw err;
      }
      const contextText = context.map((s) => `[${formatMs(s.start_ms)}] ${s.text}`).join('\n');
      await streamPost(
        '/ask',
        {
          question: `${question.trim()}\n\nKonteks terpilih dari rapat privat saya (hanya potongan ini yang saya kirim):\n${contextText}`,
          use_kb: false,
          mode: 'post',
        },
        (event, data) => {
          if (event === 'token' && typeof data.t === 'string') {
            setCloudAnswer((prev) => prev + (data.t as string));
          } else if (event === 'error') {
            setError(
              `${String(data.message || 'Jawaban gagal dibuat.')}${data.code ? ` (kode: ${String(data.code)})` : ''}`,
            );
          }
        },
      );
    } catch (err) {
      setError(messageForError(err));
    } finally {
      setCloudBusy(false);
    }
  }

  function exportLocal() {
    if (!current) return;
    const payload = {
      title: current.title,
      created_at: current.created_at,
      mode: 'private',
      segments: current.segments,
      summary: summary,
      note: 'Audio tidak ikut dalam ekspor JSON ini; audio tersimpan terpisah di IndexedDB browser.',
    };
    downloadBlob(
      new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }),
      `${current.title.replace(/[^\w\- ]+/g, '').trim() || 'rapat-privat'}.json`,
    );
  }

  async function deleteSession(id: string) {
    await privateStore.remove(id);
    setDeleting(null);
    if (current?.id === id) {
      setCurrent(null);
      setAudioBlob(null);
    }
    await refresh();
    setNotice('Sesi privat dihapus dari perangkat ini.');
  }

  async function clearAll() {
    await privateStore.clearAll();
    setCurrent(null);
    setAudioBlob(null);
    setConfirmClear(false);
    await refresh();
    setNotice('Semua data privat di perangkat ini sudah dihapus.');
  }

  function seek(ms: number) {
    const audio = audioRef.current;
    if (audio) {
      audio.currentTime = ms / 1000;
      audio.play().catch(() => undefined);
    }
  }

  const segments = current?.segments || [];

  return (
    <div className="stack room">
      <RoomHeading room="private" title="Mode Privat" description="Rekaman dan catatan tersimpan di browser ini. Menghapus data situs akan menghapus semua sesi lokal." />
      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="info">{notice}</Alert>}
      <div className="local-grid">
        <div className="stack">
          <section className="panel stack">
            <h2>Sesi baru</h2>
            <Field id="private-title" label="Judul rapat">
              <input
                id="private-title"
                className={inputCls}
                value={title}
                maxLength={200}
                disabled={recording || starting}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Rapat privat"
              />
            </Field>
            {!recording ? (
              <div className="stack">
                {speechSupported ? (
                  <>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={autoSpeech}
                        onChange={(e) => setAutoSpeech(e.target.checked)}
                      />
                      Transkripsi suara otomatis
                    </label>
                    <p className="hint">
                      Browser dapat mengirim audio ke layanan pengenalan suara eksternal. Biarkan opsi
                      ini mati untuk mengetik transkrip secara lokal.
                    </p>
                  </>
                ) : (
                  <p className="hint">Gunakan transkrip manual di browser ini.</p>
                )}
                <label className="check">
                  <input
                    type="checkbox"
                    checked={consentChecked}
                    onChange={(e) => setConsentChecked(e.target.checked)}
                  />
                  Semua peserta sudah setuju direkam.
                </label>
                <button
                  className={btnPrimary}
                  onClick={startRecording}
                  disabled={!consentChecked || starting}
                >
                  <Mic /> {starting ? 'Menyiapkan…' : 'Rekam mikrofon'}
                </button>
                <button className={btnSecondary} onClick={() => fileRef.current?.click()}>
                  <FileAudio /> Buka file lokal
                </button>
                <input
                  id="private-file"
                  aria-label="Buka audio lokal"
                  ref={fileRef}
                  type="file"
                  hidden
                  accept=".mp3,.m4a,.wav,.mp4,.webm,audio/*,video/mp4,video/webm"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = '';
                    if (f) uploadAudio(f).catch((err) => setError(messageForError(err)));
                  }}
                />
                <button className="text-action" onClick={() => openSession(newSession())}>
                  <PenLine size={16} /> Mulai dengan teks
                </button>
              </div>
            ) : (
              <div className="stack">
                <div className="deck capture-bar">
                  <i className="signal" data-on />
                  <time>{formatTimer(elapsed)}</time>
                  <span>Merekam</span>
                </div>
                {interim && <p className="muted">{interim}…</p>}
                <button className={btnDanger} onClick={stopRecording}>
                  Selesai
                </button>
              </div>
            )}
          </section>
          <section className="panel">
            <h3 className="font-medium">Tersimpan di perangkat ini</h3>
            {sessions === null && !loadError ? <Skeleton rows={2} /> : null}
            {loadError ? <ErrorState error={loadError} onRetry={refresh} /> : null}
            {sessions && sessions.length === 0 ? (
              <p className="mt-2 text-sm text-zinc-500">
                Belum ada sesi privat. Rekaman akan muncul di sini.
              </p>
            ) : null}
            <ul className="mt-3 space-y-2">
              {(sessions || []).map((s) => (
                <li
                  key={s.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800"
                >
                  <button
                    type="button"
                    disabled={recording || cloudBusy}
                    onClick={() => openSession(s)}
                    className="min-w-0 text-left focus-visible:outline-2 focus-visible:outline-teal-600"
                  >
                    <span className="block truncate font-medium">{s.title}</span>
                    <span className="text-xs text-zinc-500">
                      {formatDate(s.created_at)} · {s.segments.length} segmen
                      {s.audio ? ' · ada audio' : ''}
                    </span>
                  </button>
                  <button
                    type="button"
                    disabled={recording || cloudBusy}
                    onClick={() => setDeleting(s.id)}
                    aria-label={`Hapus sesi ${s.title}`}
                    className="shrink-0 rounded-lg px-2 py-1 text-red-700 hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-red-600 dark:text-red-300 dark:hover:bg-red-950"
                  >
                    Hapus
                  </button>
                </li>
              ))}
            </ul>
            {sessions && sessions.length > 0 ? (
              <button
                type="button"
                className={`${btnDanger} mt-4`}
                disabled={recording || cloudBusy}
                onClick={() => setConfirmClear(true)}
              >
                Hapus semua data lokal
              </button>
            ) : null}
          </section>
        </div>
        <section className={cardCls + ' stack'} aria-label="Transkrip privat">
          <h2 className="font-semibold">{current ? current.title : 'Transkrip'}</h2>
          {!current ? (
            <div className="first-use">
              <div aria-hidden="true" className="local-sheet"><LockKeyhole /></div>
              <h3>Catatan di perangkat ini</h3>
              <p>Mulai sesi baru atau pilih sesi tersimpan untuk membaca transkrip dan bertanya.</p>
            </div>
          ) : (
            <>
              {audioBlob ? (
                <div>
                  <label htmlFor="private-audio" className="mb-1 block text-sm font-medium">
                    Audio (di perangkat ini)
                  </label>
                  <audio
                    id="private-audio"
                    src={playback?.blob === audioBlob ? playback.url : undefined}
                    ref={audioRef}
                    controls
                    preload="metadata"
                    className="w-full"
                  />
                </div>
              ) : (
                <p className="text-sm text-zinc-500">Sesi ini belum punya audio.</p>
              )}

              {segments.length === 0 ? (
                <EmptyState>
                  Transkrip masih kosong.{' '}
                  {autoSpeech && speechSupported
                    ? 'Saat merekam, ucapan akan muncul di sini. Kamu juga bisa menambah teks manual di bawah.'
                    : 'Tulis atau tempel transkrip manual di bawah.'}
                </EmptyState>
              ) : (
                <ol className="max-h-96 space-y-2 overflow-y-auto pr-1">
                  {segments.map((s, i) => (
                    <li
                      key={i}
                      className="rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800"
                    >
                      <button
                        type="button"
                        onClick={() => seek(s.start_ms)}
                        className="font-mono text-xs font-medium text-teal-800 underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-teal-600 dark:text-teal-200"
                      >
                        [{formatMs(s.start_ms)}]
                      </button>
                      <SegmentEditor
                        text={s.text}
                        onSave={(text) =>
                          saveSegments(segments.map((x, j) => (j === i ? { ...x, text } : x)))
                        }
                      />
                    </li>
                  ))}
                </ol>
              )}

              <form
                className="space-y-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  addManualSegment();
                }}
              >
                <Field id="manual-segment" label="Tambah teks manual">
                  <textarea
                    id="manual-segment"
                    rows={2}
                    className={inputCls}
                    value={manualText}
                    onChange={(e) => setManualText(e.target.value)}
                    placeholder="Tulis ucapan atau catatan yang belum tertangkap transkripsi…"
                  />
                </Field>
                <button type="submit" className={btnSecondary} disabled={!manualText.trim()}>
                  Tambah segmen
                </button>
              </form>

              <div className="flex flex-wrap gap-2 border-t border-zinc-100 pt-4 dark:border-zinc-800">
                <button
                  type="button"
                  className={btnPrimary}
                  onClick={makeSummary}
                  disabled={!segments.length}
                >
                  Buat ringkasan lokal
                </button>
                <button type="button" className={btnSecondary} onClick={exportLocal}>
                  Ekspor data lokal (JSON)
                </button>
                <button
                  type="button"
                  className={btnDanger}
                  disabled={recording || cloudBusy}
                  onClick={() => setDeleting(current.id)}
                >
                  Hapus sesi ini
                </button>
              </div>

              {summary ? (
                <div className="space-y-3 rounded-xl bg-zinc-50 p-4 text-sm dark:bg-zinc-800/60">
                  <h3 className="font-semibold">Ringkasan lokal</h3>
                  {summary.points.length ? (
                    <div>
                      <p className="font-medium">Poin utama</p>
                      <ul className="mt-1 list-disc space-y-1 pl-5">
                        {summary.points.map((p, i) => (
                          <li key={i}>
                            <button
                              type="button"
                              onClick={() => seek(p.start_ms)}
                              className="font-mono text-xs text-teal-800 underline-offset-2 hover:underline dark:text-teal-200"
                            >
                              [{formatMs(p.start_ms)}]
                            </button>{' '}
                            {p.text}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : (
                    <p>Belum cukup teks untuk diringkas.</p>
                  )}
                  {summary.decisions.length ? (
                    <div>
                      <p className="font-medium">Keputusan</p>
                      <ul className="mt-1 list-disc space-y-1 pl-5">
                        {summary.decisions.map((p, i) => (
                          <li key={i}>
                            [{formatMs(p.start_ms)}] {p.text}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {summary.actions.length ? (
                    <div>
                      <p className="font-medium">Kemungkinan action items</p>
                      <ul className="mt-1 list-disc space-y-1 pl-5">
                        {summary.actions.map((p, i) => (
                          <li key={i}>
                            [{formatMs(p.start_ms)}] {p.text}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {summary.questions.length ? (
                    <div>
                      <p className="font-medium">Pertanyaan terbuka</p>
                      <ul className="mt-1 list-disc space-y-1 pl-5">
                        {summary.questions.map((p, i) => (
                          <li key={i}>
                            [{formatMs(p.start_ms)}] {p.text}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  <p className="text-xs text-zinc-500">
                    Ringkasan lokal memilih kalimat terpenting apa adanya, tanpa model bahasa.
                    Kualitasnya lebih rendah dari mode Cloud.
                  </p>
                </div>
              ) : null}

              <div className="space-y-3 border-t border-zinc-100 pt-4 dark:border-zinc-800">
                <h3 className="font-semibold">Tanya rapat ini</h3>
                <fieldset>
                  <legend className="text-sm font-medium">Cara menjawab</legend>
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    <label
                      className={`cursor-pointer rounded-xl border p-3 text-sm ${answerMode === 'local' ? 'border-teal-700 bg-teal-50 dark:bg-teal-950/40' : 'border-zinc-200 dark:border-zinc-700'}`}
                    >
                      <input
                        type="radio"
                        name="answer-mode"
                        checked={answerMode === 'local'}
                        onChange={() => setAnswerMode('local')}
                        className="mr-2 accent-teal-700"
                      />
                      <span className="font-medium">Jawab lokal</span>
                      <span className="mt-1 block text-zinc-600 dark:text-zinc-300">
                        Privat penuh. Jawaban ekstraktif dari transkrip di perangkat ini; kualitas lebih
                        rendah.
                      </span>
                    </label>
                    <label
                      className={`cursor-pointer rounded-xl border p-3 text-sm ${answerMode === 'cloud' ? 'border-teal-700 bg-teal-50 dark:bg-teal-950/40' : 'border-zinc-200 dark:border-zinc-700'}`}
                    >
                      <input
                        type="radio"
                        name="answer-mode"
                        checked={answerMode === 'cloud'}
                        onChange={() => setAnswerMode('cloud')}
                        className="mr-2 accent-teal-700"
                      />
                      <span className="font-medium">Jawab AI cloud</span>
                      <span className="mt-1 block text-zinc-600 dark:text-zinc-300">
                        Hanya potongan teks yang relevan dikirim, setelah konfirmasi. Butuh login. Audio
                        dan sisa transkrip tetap di perangkat.
                      </span>
                    </label>
                  </div>
                </fieldset>
                <form
                  className="flex flex-col gap-2 sm:flex-row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    ask();
                  }}
                >
                  <div className="flex-1">
                    <label htmlFor="private-question" className="sr-only">
                      Pertanyaan
                    </label>
                    <input
                      id="private-question"
                      className={inputCls}
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="Tanya apa saja tentang rapat ini…"
                      autoComplete="off"
                    />
                  </div>
                  <button type="submit" className={btnPrimary} disabled={!question.trim() || cloudBusy}>
                    {cloudBusy ? 'Menjawab…' : 'Tanya'}
                  </button>
                </form>

                {localAnswer ? (
                  <div
                    className="rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800"
                    aria-live="polite"
                  >
                    {localAnswer.found ? (
                      <>
                        <p className="font-medium">Dari transkrip di perangkat ini:</p>
                        <ul className="mt-2 space-y-2">
                          {localAnswer.hits.map((h, i) => (
                            <li key={i}>
                              <button
                                type="button"
                                onClick={() => seek(h.start_ms)}
                                className="font-mono text-xs font-medium text-teal-800 underline-offset-2 hover:underline dark:text-teal-200"
                              >
                                [{formatMs(h.start_ms)}]
                              </button>{' '}
                              {h.text}
                            </li>
                          ))}
                        </ul>
                      </>
                    ) : (
                      <p>
                        Tidak ditemukan di rapat atau dokumenmu. Coba ubah pertanyaan atau tambah
                        konteks.
                      </p>
                    )}
                  </div>
                ) : null}
                {cloudAnswer ? (
                  <div
                    className="rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800"
                    aria-live="polite"
                  >
                    <Markdown text={cloudAnswer} />
                  </div>
                ) : null}
                <p className="text-xs text-zinc-500">
                  Jawaban AI bisa keliru. Periksa sitasi dan transkrip asli untuk hal penting.
                </p>
              </div>
            </>
          )}
        </section>
      </div>
      <div className="row">
        <Link href="/app/live" className="text-action">
          Rekam di Cloud
        </Link>
        <Link href="/app/new" className="text-action">
          Unggah ke Cloud
        </Link>
      </div>
      <ConfirmDialog
        open={!!deleting}
        title="Hapus sesi privat?"
        body="Rekaman dan catatan sesi ini akan dihapus permanen dari browser."
        confirmLabel="Hapus sesi"
        danger
        onCancel={() => setDeleting(null)}
        onConfirm={() =>
          deleting &&
          deleteSession(deleting).catch((err) => {
            setDeleting(null);
            setError(messageForError(err));
          })
        }
      />
      <ConfirmDialog
        open={!!cloudConfirm}
        title="Kirim potongan teks ini ke AI cloud?"
        body={
          <span>
            Recaps mengirim pertanyaan dan potongan teks di bawah ini ke server. Jawaban juga dapat
            memakai referensi dan profil akunmu. Audio dan bagian transkrip lainnya tetap di perangkat
            ini.
            <span className="mt-3 block max-h-40 overflow-y-auto rounded-lg bg-zinc-100 p-3 text-left dark:bg-zinc-800">
              {(cloudConfirm || []).map((s, i) => (
                <span key={i} className="block">
                  [{formatMs(s.start_ms)}] {s.text}
                </span>
              ))}
            </span>
          </span>
        }
        confirmLabel="Ya, kirim potongan ini"
        busy={cloudBusy}
        onCancel={() => setCloudConfirm(null)}
        onConfirm={() => cloudConfirm && askCloud(cloudConfirm)}
      />
      <ConfirmDialog
        open={confirmClear}
        title="Hapus semua data lokal?"
        body="Semua sesi privat (audio dan transkrip) di browser ini dihapus permanen. Data mode Cloud di server tidak terpengaruh."
        confirmLabel="Hapus semua data lokal"
        danger
        onCancel={() => setConfirmClear(false)}
        onConfirm={clearAll}
      />
    </div>
  );
}

function SegmentEditor({ text, onSave }: { text: string; onSave: (text: string) => void }) {
  const [editing, setEditing] = React.useState(false);
  const [draft, setDraft] = React.useState(text);
  React.useEffect(() => setDraft(text), [text]);
  if (!editing) {
    return (
      <span className="mt-1 flex items-start justify-between gap-3">
        <span className="leading-relaxed">{text}</span>
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="shrink-0 text-xs text-zinc-500 underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-teal-600"
        >
          Edit
        </button>
      </span>
    );
  }
  return (
    <form
      className="mt-2 space-y-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (draft.trim()) {
          onSave(draft.trim());
          setEditing(false);
        }
      }}
    >
      <label className="sr-only">Teks segmen</label>
      <textarea
        rows={3}
        className={inputCls}
        value={draft}
        autoFocus
        onChange={(e) => setDraft(e.target.value)}
      />
      <span className="flex gap-2">
        <button type="submit" className={btnPrimary}>
          Simpan
        </button>
        <button type="button" className={btnSecondary} onClick={() => setEditing(false)}>
          Batal
        </button>
      </span>
    </form>
  );
}
