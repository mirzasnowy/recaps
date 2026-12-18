'use client';

import React from 'react';
import Link from 'next/link';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, putFileWithProgress } from '@/lib/api';
import { friendlyMessage, messageForError } from '@/lib/errors';
import { formatMs, formatTimer, LANGUAGES } from '@/lib/format';
import type { Citation, Usage } from '@/lib/types';
import AskBox from '@/components/AskBox';
import {
  Alert, btnDanger, btnPrimary, btnSecondary, cardCls, Field, inputCls, ProgressBar, Toggle,
} from '@/components/ui';

const CONSENT_TEMPLATE =
  'Rapat ini direkam dengan Recaps untuk membuat catatan. Keberatan? Mohon beri tahu.';
const MAX_BUFFERED_BYTES = 16000 * 2 * 10; // ~10 detik PCM 16 kHz mono

interface FinalSeg { idx?: number; start_ms: number; end_ms: number; text: string }
type Phase = 'idle' | 'starting' | 'recording' | 'paused' | 'reconnecting' | 'stopping' | 'done' | 'failed';

export default function LivePage() {
  const qc = useQueryClient();
  const usage = useQuery({ queryKey: ['usage'], queryFn: () => apiFetch<Usage>('/usage') });

  const [title, setTitle] = React.useState('');
  const [language, setLanguage] = React.useState('auto');
  const [useKb, setUseKb] = React.useState(true);
  const [consentChecked, setConsentChecked] = React.useState(false);
  const [phase, setPhase] = React.useState<Phase>('idle');
  const [elapsed, setElapsed] = React.useState(0);
  const [finals, setFinals] = React.useState<FinalSeg[]>([]);
  const [partial, setPartial] = React.useState('');
  const [meetingId, setMeetingId] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [warning, setWarning] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [highlightMs, setHighlightMs] = React.useState<number | null>(null);
  const [fallbackBlob, setFallbackBlob] = React.useState<Blob | null>(null);
  const [fallbackPct, setFallbackPct] = React.useState<number | null>(null);
  const [supported, setSupported] = React.useState<boolean | null>(null);

  const wsRef = React.useRef<WebSocket | null>(null);
  const ctxRef = React.useRef<AudioContext | null>(null);
  const streamsRef = React.useRef<MediaStream[]>([]);
  const recorderRef = React.useRef<MediaRecorder | null>(null);
  const chunksRef = React.useRef<Blob[]>([]);
  const bufferedRef = React.useRef<ArrayBuffer[]>([]);
  const bufferedBytesRef = React.useRef(0);
  const phaseRef = React.useRef<Phase>('idle');
  const meetingIdRef = React.useRef<string | null>(null);
  const reconnectAttemptRef = React.useRef(0);
  const reconnectTimerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const intentionalCloseRef = React.useRef(false);
  const wsFailedRef = React.useRef(false);
  const startedAtRef = React.useRef<number | null>(null);
  const pausedTotalRef = React.useRef(0);
  const pauseStartedRef = React.useRef<number | null>(null);
  const transcriptEndRef = React.useRef<HTMLDivElement>(null);

  const setPhaseBoth = (p: Phase) => { phaseRef.current = p; setPhase(p); };
  const recording = phase === 'recording' || phase === 'paused' || phase === 'reconnecting';

  React.useEffect(() => {
    setSupported(
      typeof navigator !== 'undefined' &&
      !!navigator.mediaDevices?.getUserMedia &&
      typeof AudioContext !== 'undefined',
    );
  }, []);

  // Timer
  React.useEffect(() => {
    if (!recording) return;
    const t = setInterval(() => {
      if (startedAtRef.current == null) return;
      const pausedNow = pauseStartedRef.current ? Date.now() - pauseStartedRef.current : 0;
      setElapsed(Math.max(0, Math.floor((Date.now() - startedAtRef.current - pausedTotalRef.current - pausedNow) / 1000)));
    }, 500);
    return () => clearInterval(t);
  }, [recording]);

  React.useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [finals, partial]);

  // beforeunload saat merekam
  React.useEffect(() => {
    if (!recording) return;
    const handler = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [recording]);

  // Bersihkan saat komponen dilepas
  React.useEffect(() => () => {
    intentionalCloseRef.current = true;
    if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
    try { wsRef.current?.close(); } catch { /* abaikan */ }
    streamsRef.current.forEach((s) => s.getTracks().forEach((t) => t.stop()));
    ctxRef.current?.close().catch(() => undefined);
  }, []);

  const quotaWarning = React.useMemo(() => {
    if (!usage.data || !recording) return null;
    const remainingSec = (usage.data.minutes_limit - usage.data.minutes_used) * 60;
    if (remainingSec - elapsed <= 300 && remainingSec > 0) {
      return 'Kuota menitmu hampir habis: rapat ini akan mencapai batas paket dalam waktu kurang dari 5 menit. Rapat tidak dipotong mendadak, tapi segera selesaikan dan lihat paket Plus.';
    }
    return null;
  }, [usage.data, recording, elapsed]);

  function cleanupAudio() {
    streamsRef.current.forEach((s) => s.getTracks().forEach((t) => t.stop()));
    streamsRef.current = [];
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      try { recorderRef.current.stop(); } catch { /* abaikan */ }
    }
    ctxRef.current?.close().catch(() => undefined);
    ctxRef.current = null;
  }

  async function connectWs(mid: string): Promise<WebSocket> {
    const ticket = await apiFetch<{ ticket: string; ws_url: string }>('/live/ws-ticket', {
      method: 'POST', body: { meeting_id: mid },
    });
    const wsUrl = ticket.ws_url.includes('ticket=')
      ? ticket.ws_url
      : `${ticket.ws_url}${ticket.ws_url.includes('?') ? '&' : '?'}ticket=${encodeURIComponent(ticket.ticket)}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = 'arraybuffer';
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('Koneksi real-time kehabisan waktu.')), 15000);
      ws.onopen = () => { clearTimeout(timer); resolve(); };
      ws.onerror = () => { clearTimeout(timer); reject(new Error('Koneksi real-time gagal.')); };
    });
    ws.send(JSON.stringify({
      type: 'start', meeting_id: mid, language, sample_rate: 16000,
      encoding: 'pcm_s16le', channels: 1,
    }));
    ws.onmessage = (ev) => {
      if (typeof ev.data !== 'string') return;
      let msg: Record<string, unknown>;
      try { msg = JSON.parse(ev.data) as Record<string, unknown>; } catch { return; }
      if (msg.type === 'partial') setPartial(String(msg.text || ''));
      else if (msg.type === 'final') {
        setPartial('');
        setFinals((prev) => [...prev, {
          idx: typeof msg.idx === 'number' ? msg.idx : prev.length,
          start_ms: Number(msg.start_ms || 0),
          end_ms: Number(msg.end_ms || 0),
          text: String(msg.text || ''),
        }]);
      } else if (msg.type === 'warning') {
        setWarning(friendlyMessage(String(msg.code || ''), 'Transkripsi live mulai tertinggal dari suara. Teks akan menyusul.'));
      } else if (msg.type === 'error') {
        const code = String(msg.code || 'internal_error');
        setError(`${friendlyMessage(code)} (kode: ${code})`);
        if (code === 'quota_exceeded' || code === 'server_overloaded' || code === 'server_busy') {
          wsFailedRef.current = true;
        }
      } else if (msg.type === 'closed') {
        if (phaseRef.current === 'stopping') finishDone();
      }
    };
    ws.onclose = () => {
      if (intentionalCloseRef.current || phaseRef.current === 'stopping' || phaseRef.current === 'done') return;
      if (phaseRef.current === 'recording' || phaseRef.current === 'paused' || phaseRef.current === 'reconnecting') {
        scheduleReconnect();
      }
    };
    ws.onerror = () => { /* onclose menangani reconnect */ };
    wsRef.current = ws;
    // Kirim audio yang tertahan selama putus (maks ~10 detik).
    for (const buf of bufferedRef.current) {
      if (ws.readyState === WebSocket.OPEN) ws.send(buf);
    }
    bufferedRef.current = [];
    bufferedBytesRef.current = 0;
    return ws;
  }

  function scheduleReconnect() {
    const attempt = reconnectAttemptRef.current + 1;
    reconnectAttemptRef.current = attempt;
    if (attempt > 5) {
      wsFailedRef.current = true;
      setError('Koneksi terputus dan tidak bisa disambung lagi setelah 5 kali percobaan. Rekaman lokal tetap berjalan — setelah selesai, unggah sebagai batch agar tetap ditranskrip.');
      setPhaseBoth('recording');
      return;
    }
    const delay = [1000, 2000, 4000, 8000, 8000][attempt - 1];
    setPhaseBoth('reconnecting');
    setWarning(`Koneksi terputus, mencoba menyambung lagi dalam ${delay / 1000} detik (percobaan ${attempt} dari 5)…`);
    reconnectTimerRef.current = setTimeout(async () => {
      const mid = meetingIdRef.current;
      if (!mid || intentionalCloseRef.current) return;
      try {
        await connectWs(mid);
        reconnectAttemptRef.current = 0;
        setWarning(null);
        setPhaseBoth(pauseStartedRef.current ? 'paused' : 'recording');
      } catch {
        scheduleReconnect();
      }
    }, delay);
  }

  async function start(withTab: boolean) {
    setError(null);
    setWarning(null);
    setNotice(null);
    setFallbackBlob(null);
    if (!consentChecked) {
      setError('Centang dulu konfirmasi persetujuan peserta sebelum merekam.');
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof AudioContext === 'undefined') {
      setError('Browser ini tidak mendukung perekaman. Pakai Chrome atau Edge versi terbaru di desktop.');
      return;
    }
    if (withTab && !navigator.mediaDevices.getDisplayMedia) {
      setError('Browser ini tidak mendukung rekam audio tab. Firefox dan Safari tidak mendukung audio tab lewat getDisplayMedia — pakai Chrome atau Edge, atau pilih Rekam mikrofon saja.');
      return;
    }
    setPhaseBoth('starting');
    intentionalCloseRef.current = false;
    wsFailedRef.current = false;
    reconnectAttemptRef.current = 0;
    chunksRef.current = [];
    try {
      // 1. Izin (harus dipicu klik pengguna) — persis Bagian 10.2.
      const streams: MediaStream[] = [];
      let display: MediaStream | null = null;
      if (withTab) {
        display = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
        streams.push(display);
        if (display.getAudioTracks().length === 0) {
          streams.forEach((s) => s.getTracks().forEach((t) => t.stop()));
          throw new Error('NO_TAB_AUDIO');
        }
      }
      const mic = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      streams.push(mic);
      streamsRef.current = streams;

      // 2. Buat rapat + catat persetujuan.
      const meeting = await apiFetch<{ id: string; status: string }>('/meetings', {
        method: 'POST',
        body: {
          title: title.trim() || `Rapat ${new Date().toLocaleString('id-ID')}`,
          source: 'live', language, use_kb: useKb,
        },
      });
      meetingIdRef.current = meeting.id;
      setMeetingId(meeting.id);
      await apiFetch('/consents', {
        method: 'POST',
        body: { kind: 'recording_notice', version: '1', meeting_id: meeting.id },
      }).catch(() => undefined);

      // 3. Graf audio: campur audio tab dan mikrofon, ubah ke PCM 16 kHz.
      const ctx = new AudioContext({ sampleRate: 16000 });
      ctxRef.current = ctx;
      if (ctx.state === 'suspended') await ctx.resume();
      await ctx.audioWorklet.addModule('/pcm-worklet.js');
      const mix = ctx.createGain();
      if (display) {
        ctx.createMediaStreamSource(new MediaStream(display.getAudioTracks())).connect(mix);
      }
      ctx.createMediaStreamSource(mic).connect(mix);
      const node = new AudioWorkletNode(ctx, 'pcm-worklet');
      mix.connect(node);
      // Jangan sambungkan node ke ctx.destination, agar audio tidak menggema.
      node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
        if (phaseRef.current === 'paused') return;
        const ws = wsRef.current;
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(e.data);
        } else if (!wsFailedRef.current) {
          bufferedRef.current.push(e.data);
          bufferedBytesRef.current += e.data.byteLength;
          while (bufferedBytesRef.current > MAX_BUFFERED_BYTES && bufferedRef.current.length) {
            const dropped = bufferedRef.current.shift() as ArrayBuffer;
            bufferedBytesRef.current -= dropped.byteLength;
          }
        }
      };

      // Rekaman lokal paralel (MediaRecorder) sebagai fallback jalur batch
      // bila WebSocket gagal total (Fase 4: rekam lalu unggah setelah berhenti).
      try {
        const dest = ctx.createMediaStreamDestination();
        mix.connect(dest);
        const recorder = new MediaRecorder(dest.stream);
        recorder.ondataavailable = (e) => { if (e.data.size) chunksRef.current.push(e.data); };
        recorder.start(1000);
        recorderRef.current = recorder;
      } catch {
        recorderRef.current = null;
      }

      // Berhenti berbagi dari bilah Chrome -> hentikan sesi dengan rapi.
      const onEnded = () => {
        if (phaseRef.current === 'recording' || phaseRef.current === 'paused' || phaseRef.current === 'reconnecting') {
          setNotice('Berbagi tab dihentikan, sesi rekaman ditutup dengan rapi.');
          void stop();
        }
      };
      streams.forEach((s) => s.getTracks().forEach((t) => { t.onended = onEnded; }));

      // 4. WebSocket bertiket.
      try {
        await connectWs(meeting.id);
      } catch {
        wsFailedRef.current = true;
        setWarning('Koneksi real-time gagal dibuka. Rekaman lokal tetap berjalan dan bisa diunggah sebagai batch setelah selesai.');
      }

      startedAtRef.current = Date.now();
      pausedTotalRef.current = 0;
      pauseStartedRef.current = null;
      setElapsed(0);
      setFinals([]);
      setPartial('');
      setPhaseBoth('recording');
    } catch (err) {
      cleanupAudio();
      setPhaseBoth('idle');
      if (err instanceof Error && err.message === 'NO_TAB_AUDIO') {
        setError('Centang Bagikan audio tab di jendela pemilihan. Pilih tab rapatnya (bukan jendela atau seluruh layar), lalu aktifkan opsi Bagikan audio tab.');
      } else if (err instanceof DOMException && err.name === 'NotAllowedError') {
        setError('Izin ditolak. Izinkan akses mikrofon (dan berbagi tab) untuk merekam, lalu coba lagi.');
      } else {
        setError(messageForError(err));
      }
    }
  }

  function pause() {
    if (phase !== 'recording' && phase !== 'reconnecting') return;
    pauseStartedRef.current = Date.now();
    try { wsRef.current?.send(JSON.stringify({ type: 'pause' })); } catch { /* abaikan */ }
    if (recorderRef.current?.state === 'recording') recorderRef.current.pause();
    ctxRef.current?.suspend().catch(() => undefined);
    setPhaseBoth('paused');
  }

  function resume() {
    if (phase !== 'paused') return;
    if (pauseStartedRef.current) pausedTotalRef.current += Date.now() - pauseStartedRef.current;
    pauseStartedRef.current = null;
    ctxRef.current?.resume().catch(() => undefined);
    if (recorderRef.current?.state === 'paused') recorderRef.current.resume();
    try { wsRef.current?.send(JSON.stringify({ type: 'resume' })); } catch { /* abaikan */ }
    setPhaseBoth('recording');
  }

  function finishDone() {
    intentionalCloseRef.current = true;
    if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
    try { wsRef.current?.close(); } catch { /* abaikan */ }
    wsRef.current = null;
    const recorder = recorderRef.current;
    const collect = () => {
      if (wsFailedRef.current && chunksRef.current.length) {
        setFallbackBlob(new Blob(chunksRef.current, { type: recorder?.mimeType || 'audio/webm' }));
      }
      cleanupAudio();
      setPhaseBoth('done');
      qc.invalidateQueries({ queryKey: ['meetings'] });
      qc.invalidateQueries({ queryKey: ['usage'] });
    };
    if (recorder && recorder.state !== 'inactive') {
      recorder.onstop = collect;
      try { recorder.stop(); } catch { collect(); }
      // Jangan menggantung bila onstop tidak terpanggil.
      setTimeout(() => { if (phaseRef.current === 'stopping') collect(); }, 3000);
    } else {
      collect();
    }
  }

  async function stop() {
    if (!recording && phase !== 'starting') return;
    setPhaseBoth('stopping');
    setPartial('');
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN && !wsFailedRef.current) {
      try { ws.send(JSON.stringify({ type: 'stop' })); } catch { /* abaikan */ }
      // Tunggu pesan closed; bila tidak datang, tutup sendiri.
      setTimeout(() => { if (phaseRef.current === 'stopping') finishDone(); }, 4000);
    } else {
      finishDone();
    }
  }

  async function uploadFallback() {
    if (!fallbackBlob) return;
    setError(null);
    setFallbackPct(0);
    try {
      const meeting = await apiFetch<{ id: string }>('/meetings', {
        method: 'POST',
        body: {
          title: title.trim() || `Rapat ${new Date().toLocaleString('id-ID')}`,
          source: 'upload', language, use_kb: useKb,
        },
      });
      const ext = fallbackBlob.type.includes('mp4') ? 'mp4' : 'webm';
      const up = await apiFetch<{ url: string; headers?: Record<string, string> }>(
        `/meetings/${meeting.id}/upload-url`,
        {
          method: 'POST',
          body: { filename: `rekaman-live.${ext}`, content_type: fallbackBlob.type || 'audio/webm', size_bytes: fallbackBlob.size },
        },
      );
      await putFileWithProgress(up.url, fallbackBlob, up.headers, setFallbackPct);
      await apiFetch(`/meetings/${meeting.id}/complete-upload`, { method: 'POST', body: {} });
      setFallbackBlob(null);
      setNotice('Rekaman terunggah sebagai batch dan sedang ditranskripsi.');
      qc.invalidateQueries({ queryKey: ['meetings'] });
      window.location.href = `/app/m/${meeting.id}`;
    } catch (err) {
      setError(messageForError(err));
    } finally {
      setFallbackPct(null);
    }
  }

  async function copyTemplate() {
    try {
      await navigator.clipboard.writeText(CONSENT_TEMPLATE);
      setNotice('Template pesan persetujuan tersalin. Tempel di chat rapat, ya.');
    } catch {
      setError('Gagal menyalin. Salin manual teks template di bawah.');
    }
  }

  function onCitation(c: Citation) {
    if (c.start_ms != null) setHighlightMs(c.start_ms);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Rekam langsung</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
          Rekam tab rapat (Meet, Zoom web, Teams web) plus mikrofon, atau mikrofon saja untuk tatap muka.
          Transkrip tampil live dan kamu bisa bertanya saat rapat berjalan.
        </p>
      </div>

      <Alert kind="warn">
        <p className="font-medium">Pastikan semua peserta tahu rapat ini direkam. Beberapa wilayah mewajibkan persetujuan.</p>
        <p className="mt-2">
          Template pesan untuk chat rapat: <span className="font-medium">“{CONSENT_TEMPLATE}”</span>{' '}
          <button type="button" onClick={copyTemplate}
            className="font-medium underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-teal-600">
            Salin template
          </button>
        </p>
        <label className="mt-3 flex items-start gap-2">
          <input type="checkbox" checked={consentChecked} disabled={recording}
            onChange={(e) => setConsentChecked(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-teal-700" />
          <span>Semua peserta sudah tahu dan setuju rapat ini direkam.</span>
        </label>
      </Alert>

      {supported === false ? (
        <Alert kind="error">
          Browser ini tidak mendukung perekaman. Pakai Chrome atau Edge versi terbaru di desktop.
          Firefox dan Safari tidak mendukung audio tab; untuk tatap muka kamu tetap bisa memakai mode Privat
          atau upload rekaman.
        </Alert>
      ) : null}
      {error ? <Alert kind="error">{error}</Alert> : null}
      {warning ? <Alert kind="warn">{warning}</Alert> : null}
      {quotaWarning ? <Alert kind="warn">{quotaWarning}</Alert> : null}
      {notice ? <Alert kind="success">{notice}</Alert> : null}

      <div className="grid gap-5 lg:grid-cols-5">
        <section className={`${cardCls} space-y-4 lg:col-span-2`} aria-label="Kontrol rekaman">
          <Field id="live-title" label="Judul rapat">
            <input id="live-title" className={inputCls} value={title} maxLength={200} disabled={recording}
              onChange={(e) => setTitle(e.target.value)} placeholder="Rapat tanpa judul" />
          </Field>
          <Field id="live-language" label="Bahasa">
            <select id="live-language" className={inputCls} value={language} disabled={recording}
              onChange={(e) => setLanguage(e.target.value)}>
              {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
            </select>
          </Field>
          <Toggle id="live-use-kb" label="Pakai knowledge base saya" checked={useKb}
            onChange={setUseKb} disabled={recording} />

          <p className="text-sm text-zinc-600 dark:text-zinc-300">
            Saran: pakai headphone. Tanpa headphone, mikrofon ikut menangkap suara peserta lain
            dari speaker dan teks bisa jadi ganda.
          </p>

          {!recording && phase !== 'stopping' ? (
            <div className="flex flex-col gap-2">
              <button type="button" className={btnPrimary} disabled={phase === 'starting'}
                onClick={() => start(true)}>
                {phase === 'starting' ? 'Menyiapkan…' : 'Rekam tab + mikrofon'}
              </button>
              <button type="button" className={btnSecondary} disabled={phase === 'starting'}
                onClick={() => start(false)}>
                Rekam mikrofon saja
              </button>
              <p className="text-xs text-zinc-500">
                Saat memilih tab, pilih tab rapatnya dan centang <strong>Bagikan audio tab</strong>.
              </p>
            </div>
          ) : null}

          {recording || phase === 'stopping' ? (
            <div className="space-y-4">
              <p className="flex items-center gap-3 text-lg" role="status" aria-live="polite">
                <span aria-hidden className={`rec-dot inline-block h-3.5 w-3.5 rounded-full ${phase === 'paused' ? 'bg-amber-500' : 'bg-red-600'}`} />
                <span className="font-semibold">
                  {phase === 'paused' ? 'Jeda' : phase === 'reconnecting' ? 'Menyambung lagi…' : phase === 'stopping' ? 'Mengakhiri…' : 'Merekam'}
                </span>
                <span className="font-mono" aria-label={`Durasi ${formatTimer(elapsed)}`}>{formatTimer(elapsed)}</span>
              </p>
              <div className="flex flex-wrap gap-2">
                {phase === 'paused' ? (
                  <button type="button" className={btnPrimary} onClick={resume}>Lanjut</button>
                ) : (
                  <button type="button" className={btnSecondary} onClick={pause} disabled={phase === 'stopping'}>Jeda</button>
                )}
                <button type="button" className={btnDanger} onClick={stop} disabled={phase === 'stopping'}>
                  Selesai
                </button>
              </div>
            </div>
          ) : null}

          {phase === 'done' ? (
            <div className="space-y-3">
              <Alert kind="success">
                Sesi selesai. Ringkasan dan action items dibuat di latar belakang.
                {meetingId ? (
                  <> <Link href={`/app/m/${meetingId}`} className="font-medium underline underline-offset-2">Buka detail rapat</Link></>
                ) : null}
              </Alert>
              {fallbackBlob ? (
                <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm dark:border-amber-800 dark:bg-amber-950/40">
                  <p className="font-medium">Koneksi real-time sempat gagal.</p>
                  <p className="mt-1">
                    Rekaman lokalmu utuh. Unggah sebagai batch agar tetap ditranskripsi dan diringkas.
                  </p>
                  {fallbackPct !== null ? (
                    <div className="mt-3"><ProgressBar pct={fallbackPct} label="Mengunggah rekaman" /></div>
                  ) : (
                    <button type="button" className={`${btnPrimary} mt-3`} onClick={uploadFallback}>
                      Unggah rekaman sebagai batch
                    </button>
                  )}
                </div>
              ) : null}
              <button type="button" className={btnSecondary}
                onClick={() => { setPhaseBoth('idle'); setFinals([]); setElapsed(0); setMeetingId(null); meetingIdRef.current = null; }}>
                Rekam rapat lain
              </button>
            </div>
          ) : null}
        </section>

        <section className={`${cardCls} space-y-4 lg:col-span-3`} aria-label="Transkrip live dan tanya">
          <h2 className="font-semibold">Transkrip live</h2>
          <div className="max-h-80 space-y-2 overflow-y-auto rounded-xl bg-zinc-50 p-4 text-sm dark:bg-zinc-800/60"
            aria-live="polite" aria-label="Transkrip langsung">
            {finals.length === 0 && !partial ? (
              <p className="text-zinc-500">
                {recording ? 'Menunggu suara… kalimat muncul setelah pembicara berhenti sejenak.' : 'Transkrip akan tampil di sini saat merekam.'}
              </p>
            ) : null}
            {finals.map((s, i) => (
              <p key={`${s.idx ?? i}-${i}`}
                className={`rounded-lg px-2 py-1 ${highlightMs != null && Math.abs(s.start_ms - highlightMs) < 5000 ? 'bg-teal-100 dark:bg-teal-900/60' : ''}`}>
                <span className="mr-2 font-mono text-xs text-zinc-500">[{formatMs(s.start_ms)}]</span>
                {s.text}
              </p>
            ))}
            {partial ? <p className="px-2 py-1 italic text-zinc-500">{partial}…</p> : null}
            <div ref={transcriptEndRef} />
          </div>

          <div>
            <h3 className="mb-2 font-medium">Tanya saat rapat berjalan</h3>
            {meetingId ? (
              <AskBox endpoint={`/meetings/${meetingId}/ask`} mode="live" useKbDefault={useKb}
                placeholder="Mis. Sebaiknya saya jawab apa?" onCitation={onCitation} />
            ) : (
              <p className="text-sm text-zinc-500">Kotak Tanya aktif setelah rekaman dimulai.</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
