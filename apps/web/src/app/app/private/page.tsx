'use client';
import { Friend } from '@/components/Cast';
import { RoomHeading } from '@/components/RoomHeading';
import { FileAudio, Mic, PenLine, SlidersHorizontal, AudioLines, ChevronDown } from 'lucide-react';

import React from 'react';
import Link from 'next/link';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter, useSearchParams } from 'next/navigation';
import { canUseWhisper, recognizeHere, installed, type WhisperSize } from '@/lib/browser-whisper';
import { WhisperDownload } from '@/components/WhisperDownload';
import { useOptions } from '@/components/Access';
import { useDeviceAI } from '@/components/DeviceAI';
import { SegmentLanguage } from '@/components/MeetingSurface';
import { accountAiRequest, missingBrowserKey, useTextConnection } from '@/lib/account-ai';
import { destination, processText, providers, transcribe } from '@/lib/device-ai';
import { apiFetch, currentUser, downloadBlob } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatDate, formatMs, formatTimer } from '@/lib/format';
import { Markdown } from '@/lib/markdown';

import {
  answerLocal,
  privateStore,
  relevantContext,
  summarizeLocal,
  type LocalAnswer,
  type LocalSummary,
  type LocalTranscription,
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

// Only the tab that started a job can resume it once after an interruption.
const resumeKey = 'recaps-private-transcription';

function takeRecovery(run: LocalTranscription) {
  try {
    if (sessionStorage.getItem(resumeKey) !== run.id) return false;
    sessionStorage.removeItem(resumeKey);
    return true;
  } catch {
    return false;
  }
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
  const options = useOptions();
  const feedback = React.useRef<HTMLDivElement>(null);
  const params = useSearchParams();
  const router = useRouter();
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser, retry: false, networkMode: 'always' });
  const qc = useQueryClient();
  const ai = useDeviceAI();
  const { checking: checkingAI, missing: missingAI, connection: accountConnection,
    selection: accountSelection, label: accountProviderLabel } = useTextConnection(ai.account);
  const [pending, setPending] = React.useState<{
    task: 'summary' | 'ask' | 'audio';
    target: string;
    model?: string;
    account?: string | null;
    context: string;
    excerpts?: { text: string; start_ms: number; end_ms: number }[];
  } | null>(null);
  const started = React.useRef('');
  const start = params.get('start');
  const [method, setMethod] = React.useState<'record' | 'file' | 'text'>(
    start === 'file' ? 'file' : start === 'text' ? 'text' : 'record',
  );
  const [localProgress, setLocalProgress] = React.useState('');
  const [language, setLanguage] = React.useState('');
  const [whisperSize, setWhisperSize] = React.useState<WhisperSize>('tiny');
  const [whisperReady, setWhisperReady] = React.useState<boolean | null>(null);
  const job = React.useRef<AbortController | null>(null);
  const [saving, setSaving] = React.useState(false);
  const [localAnswer, setLocalAnswer] = React.useState<LocalAnswer | null>(null);
  const [cloudAnswer, setCloudAnswer] = React.useState('');
  const [cloudCitations, setCloudCitations] = React.useState<{
    ref: string; start_ms: number; quote: string;
  }[]>([]);
  const [cloudBusy, setCloudBusy] = React.useState(false);

  const [notice, setNotice] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (error) feedback.current?.scrollIntoView({ block: 'nearest' });
  }, [error]);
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
    setError(null);
    setNotice(null);
    setCurrent(s);
    if (s.localTranscription) setWhisperSize(s.localTranscription.model ?? 'tiny');
    setLanguage(s.localTranscription?.language ?? '');
    if (s.localTranscription?.state === 'running') {
      setNotice('Transkripsi terputus. Rekaman tersimpan.');
    } else if (s.localTranscription?.state === 'failed') {
      setError(s.localTranscription.message || 'Transkripsi gagal. Rekaman masih tersimpan.');
    } else if (s.localTranscription?.state === 'cancelled') {
      setNotice(s.localTranscription.message || 'Transkripsi dibatalkan. Rekaman tetap tersimpan.');
    }
    setQuestion('');
    setManualText('');
    setPending(null);
    setTitle(s.title);
    segmentsRef.current = s.segments;
    setSummary(null);
    setLocalAnswer(null);
    setCloudAnswer('');
    setAudioBlob(s.audio ?? null);
  }

  React.useEffect(() => {
    const hash = window.location.hash;
    if (hash === '#ai' || hash === '#sync')
      router.replace('/app/settings?tab=' + (hash === '#sync' ? 'cloud' : 'ai'));
  }, [router]);
  async function persist(session: PrivateSession) {
    try {
      await privateStore.save(session);
    } catch {
      throw new Error(
        'Belum bisa menyimpan di browser ini. Periksa izin dan ruang penyimpanan, lalu coba lagi.',
      );
    }
    void qc.invalidateQueries({ queryKey: ['device-library'] });
    setCurrent(session);
    setTitle(session.title);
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
          title: title.trim() || session.title || 'Rapat privat',
          audio: blob,
          audio_type: blob.type,
          segments: segmentsRef.current,
        };
        setAudioBlob(blob);
        setCurrent(saved);
        setSaving(true);
        try {
          await persist(saved);
        } catch (err) {
          setError(messageForError(err) + ' Unduh audio sekarang agar tidak hilang.');
          return;
        } finally {
          setSaving(false);
        }
        setNotice('Rekaman tersimpan.');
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
        setError('Izin mikrofon ditolak. Buka izin situs di bilah alamat, pilih Mikrofon → Izinkan, lalu tekan Rekam lagi. Kamu juga bisa unggah audio lokal.');
      } else {
        setError(messageForError(err));
      }
    } finally {
      setStarting(false);
    }
  }

  function setWarningSpeech() {
    setNotice(
      'Teks langsung dari browser berhenti. Rekaman tetap berjalan. Kamu bisa menyunting transkrip setelah selesai.',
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
      title: (!current && title.trim()) || file.name.replace(/\.[^.]+$/, ''),
      audio: file,
      audio_type: file.type,
      segments: [],
    };
    segmentsRef.current = [];
    setSaving(true);
    try {
      await persist(session);
    } finally {
      setSaving(false);
    }
    setAudioBlob(file);
    setLanguage('');
    rememberOpenSession(session.id);
    setSummary(null);
    setLocalAnswer(null);
    setCloudAnswer('');
    setNotice('Rekaman tersimpan.');
    if (fileRef.current) fileRef.current.value = '';
    requestAnimationFrame(() => document.getElementById('note-heading')?.focus());
  }

  async function saveSegments(segments: PrivateSegment[]) {
    if (!current) return;
    segmentsRef.current = segments;
    await persist({
      ...current,
      title: title.trim() || current.title || 'Rapat privat',
      segments,
      summary: undefined,
    });
    setSummary(null);
    setCloudAnswer('');
  }

  async function addManualSegment() {
    if (saving || !current || !manualText.trim()) return;
    const last = current.segments[current.segments.length - 1];
    const start = last ? last.end_ms : 0;
    setSaving(true);
    try {
      await saveSegments([
        ...current.segments,
        { start_ms: start, end_ms: start + 5000, text: manualText.trim() },
      ]);
      setManualText('');
    } finally {
      setSaving(false);
    }
  }

  function prepare(task: 'ask' | 'summary' | 'audio') {
    if (!current) return;
    setError(null);
    if (task === 'ask' && current.localTranscription && current.localTranscription.state !== 'done') {
      setError('Transkrip masih sebagian. Lanjutkan transkripsi sebelum menanyakan isi seluruh rapat.');
      return;
    }
    const profile = ai.profiles[task === 'audio' ? 'audio' : 'text'];
    if (task === 'ask') {
      setLocalAnswer(null);
      setCloudAnswer('');
      setCloudCitations([]);
    }
    if (task !== 'audio' && ai.account && checkingAI) {
      setError('Memuat koneksi model bahasa. Coba lagi sebentar lagi.');
      return;
    }
    if (task !== 'audio' && missingAI) {
      setError(missingBrowserKey);
      return;
    }
    if ((profile.provider === 'local' || (task !== 'audio' && ai.account)) &&
        !(task !== 'audio' && accountSelection)) {
      if (task === 'ask') setLocalAnswer(answerLocal(question, current.segments));
      if (task === 'summary') setSummary(summarizeLocal(current.segments));
      return;
    }
    if (!ai.account && profile.provider === 'recaps' && (!me.data || me.isError)) {
      setError('Masuk dulu untuk memakai AI Recaps, atau pilih kunci sendiri di Atur AI.');
      return;
    }
    try {
      if (profile.provider === 'recaps' && options.data?.extractive && !accountSelection)
        throw new Error(
          'AI Recaps belum tersedia. Buka AI & salinan lalu pilih Di perangkat atau penyedia lain.',
        );
      const excerpts = task === 'ask' && current.segments.length > 60 ? relevantContext(question, current.segments) : current.segments;
      setPending({
        task,
        account: ai.account,
        model: task !== 'audio' && accountSelection
          ? accountSelection.provider + '/' + accountSelection.model : undefined,
        target: task !== 'audio' && accountSelection
          ? 'Recaps dan ' + (accountProviderLabel || 'penyedia akun')
          : destination(profile),
        excerpts: task === 'ask' ? excerpts.slice(0, 200) : undefined,
        context:
          task === 'audio' ? '' : excerpts.map((s) => '[' + formatMs(s.start_ms) + '] ' + s.text).join('\n'),
      });
    } catch (err) {
      setError(messageForError(err));
    }
  }

  async function processSelection() {
    if (!pending || !current || cloudBusy) return;
    const { task, context, excerpts } = pending;
    setPending(null);
    setCloudBusy(true);
    try {
      if (task === 'audio' && audioBlob) {
        const text = await transcribe(ai.profiles.audio, audioBlob);
        const duration = audioRef.current?.duration;
        await saveSegments([
          ...current.segments,
          {
            start_ms: 0,
            end_ms: duration && Number.isFinite(duration) ? Math.round(duration * 1000) : 0,
            text,
          },
        ]);
        setNotice('Transkrip ditambahkan ke catatan di perangkat ini.');
      } else {
        const query = task === 'ask' ? question.trim() : '';
        const model = accountSelection && accountSelection.provider + '/' + accountSelection.model;
        if (pending.account !== ai.account || pending.model !== (model || undefined))
          throw new Error('Koneksi berubah. Periksa tujuan dan coba lagi.');
        const credentials = pending.model ? await accountAiRequest(ai.account, accountConnection) : {};
        if (pending.model && !accountConnection && (!credentials.aiKey || credentials.aiModel !== pending.model))
          throw new Error(missingBrowserKey);
        const response = pending.model ? await apiFetch<{
          text: string; citations?: typeof cloudCitations;
        }>('/device/assist', {
          method: 'POST', body: { context, question: query, excerpts },
          ...credentials, aiModel: pending.model,
        }) : { text: await processText(ai.profiles.text, context, query), citations: [] };
        const reply = response.text;
        if (task === 'summary') {
          await persist({ ...current, summary: reply });
          setSummary(null);
        } else {
          setCloudAnswer(reply);
          setCloudCitations(response.citations || []);
        }
        if (accountSelection || ai.profiles.text.provider === 'recaps') void qc.invalidateQueries({ queryKey: ['usage'] });
      }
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
      summary: current.summary || summary,
      note: 'Audio tidak ikut dalam ekspor JSON ini; audio tersimpan terpisah di IndexedDB browser.',
    };
    downloadBlob(
      new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }),
      `${current.title.replace(/[^\w\- ]+/g, '').trim() || 'rapat-privat'}.json`,
    );
  }

  async function deleteSession(id: string) {
    await privateStore.remove(id);
    void qc.invalidateQueries({ queryKey: ['device-library'] });
    setDeleting(null);
    if (current?.id === id) {
      setTitle('');
      setMethod('record');
      setCurrent(null);
      setAudioBlob(null);
    }
    await refresh();
    setNotice('Sesi privat dihapus dari perangkat ini.');
  }

  async function clearAll() {
    await privateStore.clearAll();
    void qc.invalidateQueries({ queryKey: ['device-library'] });
    setCurrent(null);
    setAudioBlob(null);
    setTitle('');
    setMethod('record');
    setConfirmClear(false);
    await refresh();
    setNotice('Semua data privat di perangkat ini sudah dihapus.');
  }

  function startText() {
    setMethod('text');
    if (!current) openSession({ ...newSession(), title });
    requestAnimationFrame(() => document.getElementById('manual-segment')?.focus());
  }

  function seek(ms: number) {
    const audio = audioRef.current;
    if (audio) {
      audio.currentTime = ms / 1000;
      audio.play().catch(() => undefined);
    }
  }

  React.useEffect(() => {
    let active = true;
    setWhisperReady(null);
    installed(whisperSize)
      .then((ok) => { if (active) setWhisperReady(ok); })
      .catch(() => { if (active) setWhisperReady(false); });
    return () => { active = false; };
  }, [whisperSize]);

  React.useEffect(() => () => job.current?.abort(), []);

  function rememberOpenSession(id: string) {
    const route = '?open=' + encodeURIComponent(id);
    started.current = route;
    window.history.replaceState(window.history.state, '', '/app/private' + route);
  }

  const transcribeLocally = React.useCallback(async (
    session: PrivateSession, recording: Blob, selectedLanguage: string, size: WhisperSize, recovering = false,
  ) => {
    if (job.current) return;
    const controller = new AbortController();
    job.current = controller;
    document.documentElement.dataset.privateTranscribing = 'true';
    setError(null);
    setNotice(null);
    setLocalProgress('Memeriksa model…');
    let sessionId = session.id;
    let previous = session.localTranscription;
    const resume = previous?.language === selectedLanguage && previous.state !== 'done' &&
      (previous.model ?? 'tiny') === size
      ? previous.processedSamples ?? 0 : 0;
    let run: LocalTranscription = {
      id: crypto.randomUUID(), language: selectedLanguage, model: size, state: 'running', processedSamples: resume,
    };
    const keep = (session: PrivateSession) => session.segments;
    let startedRun = false;
    let recognized = false;
    try {
      if (!canUseWhisper() || !(await installed(size))) {
        setWhisperReady(false);
        return;
      }
      controller.signal.throwIfAborted();
      // A fresh pass must not mix two decoders' text or erase edits in the previous note.
      if (!resume && session.segments.length) {
        const copy: PrivateSession = {
          id: crypto.randomUUID(), title: session.title + (size === 'base' ? ' (Base)' : ' (Tiny)'),
          created_at: new Date().toISOString(), segments: [], audio: recording, audio_type: session.audio_type,
        };
        await privateStore.save(copy);
        sessionId = copy.id;
        rememberOpenSession(sessionId);
        previous = undefined;
        setCurrent(copy);
        setTitle(copy.title);
        setSummary(null);
        setCloudAnswer('');
        setLocalAnswer(null);
        segmentsRef.current = [];
        await refresh();
        controller.signal.throwIfAborted();
      }
      const marked = await privateStore.updateTranscription(sessionId, run, keep, true, previous?.id);
      if (!marked) throw new Error('Sesi berubah. Buka kembali dari riwayat.');
      startedRun = true;
      recognized = resume > 0 && marked.segments.length > 0;
      rememberOpenSession(sessionId);
      if (!recovering) {
        try {
          sessionStorage.setItem(resumeKey, run.id);
        } catch {
          // Manual resume still works if session storage is disabled.
        }
      }
      function mergeSegments(session: PrivateSession, batch: PrivateSegment[]) {
        if (!batch.length) return session.segments;
        const key = (item: PrivateSegment) => JSON.stringify([item.start_ms, item.end_ms, item.text]);
        const merged = new Map(session.segments.map((item) => [key(item), item]));
        for (const item of batch) merged.set(key(item), item);
        return [...merged.values()].sort((a, b) => a.start_ms - b.start_ms);
      }
      const processedSamples = await recognizeHere(recording, selectedLanguage, controller.signal, setLocalProgress,
        resume, async (batch, cursor) => {
          const checkpoint = { ...run, processedSamples: cursor };
          const saved = await privateStore.updateTranscription(sessionId, checkpoint,
            (session) => mergeSegments(session, batch));
          if (!saved) throw new Error('Sesi transkripsi ini sudah ditutup atau diganti.');
          run = checkpoint;
          recognized ||= batch.length > 0;
          segmentsRef.current = saved.segments;
          setCurrent(saved);
        }, size);
      controller.signal.throwIfAborted();
      if (!recognized) {
        run = { ...run, processedSamples: 0 };
        throw new Error('Whisper tidak menemukan ucapan. Periksa rekaman atau pilih bahasa lain.');
      }
      const saved = await privateStore.updateTranscription(sessionId, { ...run, state: 'done', processedSamples }, keep);
      if (!saved) throw new Error('Sesi transkripsi ini sudah ditutup atau diganti.');
      segmentsRef.current = saved.segments;
      setCurrent(saved);
      setSummary(null);
      setCloudAnswer('');
      setLocalAnswer(null);
      void qc.invalidateQueries({ queryKey: ['device-library'] });
      setNotice('Transkrip tersimpan. ' + saved.segments.length + ' segmen.');
      await refresh();
    } catch (err) {
      const cancelled = controller.signal.aborted;
      const message = cancelled ? 'Transkripsi dibatalkan. Rekaman tetap tersimpan.' : messageForError(err);
      if (startedRun) {
        await privateStore.updateTranscription(sessionId,
          { ...run, state: cancelled ? 'cancelled' : 'failed', message }, keep)
          .then((saved) => { if (saved) setCurrent(saved); }).catch(() => {});
      }
      if (cancelled) setNotice(message);
      else {
        setError(message);
        installed(size).then(setWhisperReady).catch(() => setWhisperReady(false));
      }
    } finally {
      takeRecovery(run);
      job.current = null;
      delete document.documentElement.dataset.privateTranscribing;
      setLocalProgress('');
    }
  }, [qc, refresh]);

  React.useEffect(() => {
    if (!sessions) return;
    const route = window.location.search;
    if (!route) {
      started.current = '';
      return;
    }
    if (started.current === route || recorderRef.current?.state === 'recording' || job.current) return;
    started.current = route;
    const selected = sessions.find((s) => s.id === params.get('open'));
    if (selected) {
      openSession(selected);
      setMethod(selected.audio ? 'file' : 'text');
      const interrupted = selected.localTranscription;
      if (selected.audio && interrupted?.state === 'running' && takeRecovery(interrupted)) {
        void transcribeLocally(selected, selected.audio, interrupted.language, interrupted.model ?? 'tiny', true);
      }
    } else if (params.has('open'))
      setError(
        'Catatan ini tidak ditemukan di browser ini. Coba buka di perangkat asal atau periksa salinan di cloud.',
      );
    else if (start === 'text') {
      setMethod('text');
      openSession({ id: crypto.randomUUID(), title: '', created_at: new Date().toISOString(), segments: [] });
      requestAnimationFrame(() => document.getElementById('manual-segment')?.focus());
    } else if (start === 'file' || start === 'record') {
      setMethod(start);
      requestAnimationFrame(() => document.getElementById('start-' + start)?.focus());
    }
  }, [params, sessions, start, transcribeLocally]);

  const segments = current?.segments || [];
  const saved = sessions?.some((session) => session.id === current?.id);
  const settings =
    '/app/settings?tab=ai' + (saved && current ? '&open=' + encodeURIComponent(current.id) : '');
  const settingsBusy = recording || starting || cloudBusy || saving || !!localProgress;
  if (!loadError && (start === 'text' || params.has('open')) && sessions === null)
    return <Skeleton rows={3} />;
  if (!loadError && start === 'text' && !current && !started.current) return <Skeleton rows={3} />;

  return (
    <div className="stack room device-room">
      <RoomHeading
        room="private"
        title="Mode Privat"
        action={
          settingsBusy ? (
            <button className={btnSecondary} aria-label="AI & salinan" disabled>
              <SlidersHorizontal size={16} />
              <span>AI & salinan</span>
            </button>
          ) : (
            <Link className={btnSecondary} href={settings} aria-label="AI & salinan" title="AI & salinan">
              <SlidersHorizontal size={16} />
              <span>AI & salinan</span>
            </Link>
          )
        }
      />
      {missingAI && (
        <p role="status" className="hint">Kunci tidak tersedia di browser ini.{' '}
          <Link className="underline" href={settings + '#llm'}>Atur AI</Link>
        </p>
      )}
      {accountSelection && accountProviderLabel && (
        <p className="hint">{accountProviderLabel} {accountSelection.model}</p>
      )}
      {cloudBusy && <p role="status">Memproses dengan {accountProviderLabel || 'penyedia pilihanmu'}…</p>}
      {error && (
        <div ref={feedback}>
          <Alert kind="error">{error}</Alert>
        </div>
      )}
      {notice && <Alert kind="info">{notice}</Alert>}
      {localProgress && (
        <div className="spread">
          <p role="status">{localProgress}</p>
          <button type="button" onClick={() => job.current?.abort()} className={btnSecondary}>
            Batalkan transkripsi
          </button>
        </div>
      )}
      <fieldset className="local-grid min-w-0" disabled={cloudBusy || saving || !!localProgress}
        data-has-file={!!audioBlob && method === 'file' && !recording}>
        <section className="panel stack private-capture">
          <h2 className={recording ? undefined : 'sr-only'}>{recording ? 'Sedang merekam' : current ? 'Rapat aktif' : 'Mulai rapat'}</h2>
          {!recording && (
            <div className="capture-choice" role="group" aria-label="Cara memulai">
              <button type="button" aria-pressed={method === 'record'} onClick={() => setMethod('record')}>
                <Mic size={16} />
                Rekam
              </button>
              <button type="button" aria-pressed={method === 'file'} onClick={() => setMethod('file')}>
                <FileAudio size={16} />
                File
              </button>
              <button type="button" aria-pressed={method === 'text'} onClick={startText}>
                <PenLine size={16} />
                Teks
              </button>
            </div>
          )}
          <Field id="private-title" label="Judul rapat">
            <input
              id="private-title"
              className={inputCls}
              value={title}
              maxLength={200}
              disabled={recording || starting}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Misalnya, Rapat tim desain"
            />
          </Field>
          {!recording ? (
            <div className="stack">
              {method === 'record' && (
                <>
                  {speechSupported ? (
                    <>
                      <div className="speech-option">
                        <label className="check">
                          <input
                            type="checkbox"
                            checked={autoSpeech}
                            onChange={(e) => setAutoSpeech(e.target.checked)}
                          />
                          Teks langsung dari browser
                        </label>
                        <p className="hint">
                          {ai.profiles.audio.provider === 'whisper'
                            ? 'Teks langsung bisa mengirim audio keluar. Matikan untuk Whisper lokal.'
                            : 'Browser bisa mengirim audio ke layanan pengenalan suara.'}
                        </p>
                      </div>
                    </>
                  ) : (
                    <p className="hint">
                      Teks langsung tidak tersedia. Gunakan Whisper setelah merekam.
                    </p>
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
                    id="start-record"
                    onClick={startRecording}
                    disabled={!consentChecked || starting}
                  >
                    <Mic /> {starting ? 'Menyiapkan…' : 'Rekam mikrofon'}
                  </button>
                </>
              )}
              {method === 'file' && (
                <>
                  <button id="start-file" className={btnPrimary} onClick={() => fileRef.current?.click()}>
                    <FileAudio /> {current ? 'Buka file baru' : 'Pilih file'}
                  </button>
                </>
              )}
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
              {saved && (
                <button
                  className="text-action"
                  onClick={() => {
                    setMethod('text');
                    openSession({ ...newSession(), title: '' });
                    requestAnimationFrame(() => document.getElementById('private-title')?.focus());
                  }}
                >
                  <PenLine size={16} /> Buat catatan baru
                </button>
              )}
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
        <section className={cardCls + ' stack'} aria-label="Transkrip privat">
          <h2 id="note-heading" tabIndex={-1}>
            {current ? title.trim() || 'Catatan baru' : 'Transkrip'}
          </h2>
          {!current ? (
            <div className="first-use">
              <Friend index={3} size={85} />
              <h3>Catatan di perangkat ini</h3>
              <button className="text-action" type="button" onClick={startText}>
                <PenLine />
                Mulai dengan teks
              </button>
            </div>
          ) : (
            <>
              {audioBlob ? (
                <div>
                  <label htmlFor="private-audio" className="mb-1 block text-sm font-medium">
                    Audio di perangkat
                  </label>
                  <audio
                    id="private-audio"
                    src={playback?.blob === audioBlob ? playback.url : undefined}
                    ref={audioRef}
                    controls
                    preload="metadata"
                    className="w-full"
                  />
                  {['local', 'whisper'].includes(ai.profiles.audio.provider) ? (
                    <div className="local-asr stack">
                      <label>
                        Bahasa rekaman
                        <select
                          value={language}
                          className={inputCls}
                          onChange={(e) => setLanguage(e.target.value)}
                        >
                          <option value="">Deteksi otomatis</option>
                          <option value="id-en">Campuran Indonesia–Inggris</option>
                          <option value="indonesian">Indonesia</option>
                          <option value="english">Inggris</option>
                        </select>
                      </label>
                      <label>
                        Model transkripsi
                        <select className={inputCls} value={whisperSize}
                          onChange={(event) => {
                            setWhisperReady(null);
                            setWhisperSize(event.target.value === 'base' ? 'base' : 'tiny');
                          }}>
                          <option value="tiny">Tiny (ringan)</option>
                          <option value="base">Base (lebih akurat, lebih berat)</option>
                        </select>
                      </label>
                      {localProgress ? null : whisperReady === null ? <p role="status">Memeriksa model…</p> :
                        whisperReady ? (
                          <button type="button" className={btnPrimary}
                            onClick={() => transcribeLocally(current, audioBlob, language, whisperSize)}
                            disabled={!!localProgress}>
                            <AudioLines />
                            {current.localTranscription?.processedSamples &&
                              current.localTranscription.state !== 'done' &&
                              current.localTranscription.language === language &&
                              (current.localTranscription.model ?? 'tiny') === whisperSize
                              ? 'Lanjutkan transkripsi' : current.segments.length
                                ? 'Transkripsi di salinan baru' : 'Transkripsi di perangkat'}
                          </button>
                        ) : <WhisperDownload key={whisperSize} size={whisperSize} onReady={() => setWhisperReady(true)} />}
                    </div>
                  ) : !ai.profiles.audio.key ? (
                    <Link className={btnSecondary + ' mt-3'} href={settings + '#audio'}>Atur transkripsi</Link>
                  ) : (
                    <button className={btnSecondary + ' mt-3'} type="button" onClick={() => prepare('audio')}>
                      <AudioLines />
                      Buat transkrip
                    </button>
                  )}
                </div>
              ) : null}

              {segments.length === 0 ? (
                recording && autoSpeech && speechSupported ? (
                  <p className="hint">Ucapan akan muncul di sini.</p>
                ) : null
              ) : (
                <ol aria-label="Segmen transkrip" className="max-h-96 space-y-2 overflow-y-auto pr-1">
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
                      {s.language === null
                        ? <span className="ml-2 text-xs text-zinc-500">Bahasa belum pasti</span>
                        : <SegmentLanguage language={s.language} />}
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
                  void addManualSegment().catch(() =>
                    setError('Catatan belum tersimpan. Periksa ruang penyimpanan browser.'),
                  );
                }}
              >
                <Field id="manual-segment" label="Tambah teks manual">
                  <textarea
                    id="manual-segment"
                    rows={segments.length ? 2 : 4}
                    className={inputCls}
                    value={manualText}
                    onChange={(e) => setManualText(e.target.value)}
                    placeholder="Tulis atau tempel bagian transkrip di sini…"
                  />
                </Field>
                <button type="submit" className={btnSecondary} disabled={!manualText.trim()}>
                  Tambah segmen
                </button>
              </form>

              <div className="row note-actions">
                {!!segments.length && (
                  <button
                    type="button"
                    className={btnPrimary}
                    onClick={() => missingAI ? router.push(settings + '#llm') : prepare('summary')}
                    disabled={!segments.length}
                  >
                    {missingAI ? 'Atur kunci untuk ringkasan' :
                      !accountSelection && (ai.account || ai.profiles.text.provider === 'local')
                      ? 'Buat ringkasan lokal' : 'Buat ringkasan'}
                  </button>
                )}
                {saved && (
                  <details>
                    <summary>
                      Kelola catatan <ChevronDown size={16} />
                    </summary>
                    <div className="stack">
                      <button type="button" className="text-action" onClick={exportLocal}>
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
                  </details>
                )}
              </div>

              {current.summary && !summary && (
                <div className="stack">
                  <h3>Ringkasan</h3>
                  <Markdown text={current.summary} />
                </div>
              )}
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
                      <p className="font-medium">Usulan tindak lanjut</p>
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
                    Ringkasan ini mengambil kalimat penting langsung dari transkrip di perangkatmu.
                  </p>
                </div>
              ) : null}

              {!!segments.length && (
                <div className="space-y-3 border-t border-zinc-100 pt-4 dark:border-zinc-800">
                  <div className="spread">
                    <h3 className="font-semibold">Tanya rapat ini</h3>
                    {!settingsBusy && (
                      <Link className="hint underline" href={settings + '#llm'}>
                        {accountSelection
                          ? 'Atur AI'
                          : ai.account || ai.profiles.text.provider === 'local'
                            ? missingAI ? 'Atur kunci' : 'Pakai LLM sendiri (BYOK)'
                            : providers[ai.profiles.text.provider][0]}
                      </Link>
                    )}
                  </div>
                  <p className="hint">
                    {!accountSelection && (ai.account || ai.profiles.text.provider === 'local')
                      ? missingAI ? 'Masukkan kunci di Atur AI.' : 'Pencarian lokal.'
                      : 'Periksa kutipan sebelum dikirim.'}
                  </p>
                  <form
                    className="flex flex-col gap-2 sm:flex-row"
                    onSubmit={(e) => {
                      e.preventDefault();
                      prepare('ask');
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
                    <button
                      type="submit"
                      className={btnPrimary}
                      disabled={!question.trim() || cloudBusy || !segments.length}
                    >
                      {cloudBusy ? 'Menjawab…' : 'Tanya'}
                    </button>
                  </form>

                  {localAnswer ? (
                    <div
                      className="rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800"
                      aria-live="polite"
                    >
                      {!!localAnswer.missingDecisions?.length && (
                        <p>Belum ditemukan kutipan untuk keputusan {localAnswer.missingDecisions.join(', ')}.</p>
                      )}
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
                          Tidak ditemukan di rapat atau dokumenmu. Coba ubah pertanyaan atau tambah konteks.
                        </p>
                      )}
                    </div>
                  ) : null}
                  {cloudAnswer ? (
                    <div
                      className="rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800"
                      aria-live="polite"
                    >
                      <Markdown text={cloudAnswer} onCitation={(ref) => {
                        const cite = cloudCitations.find((item) => item.ref === ref);
                        if (cite) seek(cite.start_ms);
                      }} />
                      {cloudCitations.map((cite) => (
                        <p className="hint" key={cite.ref}>
                          [{cite.ref}] {formatMs(cite.start_ms)} {cite.quote}
                        </p>
                      ))}
                    </div>
                  ) : null}
                  <p className="text-xs text-zinc-500">
                    Periksa sitasi jawaban AI.
                  </p>
                </div>
              )}
            </>
          )}
        </section>
        <section className="panel private-history">
          <h2>Riwayat di perangkat ini</h2>
          {sessions === null && !loadError ? <Skeleton rows={2} /> : null}
          {loadError ? <ErrorState error={loadError} onRetry={refresh} /> : null}
          {sessions && sessions.length === 0 ? (
            <p className="mt-2 text-sm text-zinc-500">Belum ada sesi.</p>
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
                  onClick={() => {
                    openSession(s);
                    setMethod(s.audio ? 'file' : 'text');
                    requestAnimationFrame(() => document.getElementById('note-heading')?.focus());
                  }}
                  className="min-w-0 text-left focus-visible:outline-2 focus-visible:outline-teal-600"
                >
                  <span className="block truncate font-medium">{s.title}</span>
                  <span className="text-xs text-zinc-500">
                    {formatDate(s.created_at)}, {s.segments.length} segmen
                    {s.audio ? ', ada audio' : ''}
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
              className="text-action mt-3 local-delete"
              disabled={recording || cloudBusy}
              onClick={() => setConfirmClear(true)}
            >
              Hapus semua data lokal
            </button>
          ) : null}
        </section>
      </fieldset>
      {me.data && !me.isError && (
        <div className="row cloud-alternative">
          <Link href="/app/live" className="text-action">
            Rekam di cloud
          </Link>
          <Link href="/app/new" className="text-action">
            Unggah ke cloud
          </Link>
        </div>
      )}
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
        open={!!pending}
        title={'Kirim ke ' + pending?.target + '?'}
        body={
          <span>
            {pending?.task === 'audio'
              ? 'Rekaman lengkap akan dikirim. Hasil ditambahkan ke transkrip di perangkat ini.'
              : pending?.task === 'summary'
                ? 'Seluruh transkrip dikirim untuk membuat ringkasan.'
                : 'Pertanyaan dan kutipan berikut akan dikirim.'}{' '}
            {pending?.target === 'AI Recaps'
              ? 'Memakai 1 permintaan AI Recaps.'
              : 'Biaya mengikuti akun penyedia yang kamu pilih.'}
            {pending?.context && (
              <span className="block max-h-40 overflow-auto mt-3 whitespace-pre-wrap">{pending.context}</span>
            )}
          </span>
        }
        confirmLabel="Kirim dan proses"
        busy={cloudBusy}
        onCancel={() => setPending(null)}
        onConfirm={processSelection}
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
