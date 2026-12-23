'use client';

import { Mic, Monitor, Pause, Play, Square, Copy } from 'lucide-react';
import { Friend } from '@/components/Cast';
import { MeetingSurface, Utterance } from '@/components/MeetingSurface';
import React from 'react';
import Link from 'next/link';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, putFileWithProgress } from '@/lib/api';
import { friendlyMessage, messageForError } from '@/lib/errors';
import { formatMs, formatTimer, LANGUAGES } from '@/lib/format';
import type { Citation, Usage } from '@/lib/types';
import AskBox from '@/components/AskBox';
import {
  Alert,
  btnDanger,
  btnPrimary,
  btnSecondary,
  cardCls,
  Field,
  inputCls,
  ProgressBar,
  Toggle,
} from '@/components/ui';

const CONSENT_TEMPLATE = 'Rapat ini direkam dengan Recaps untuk membuat catatan. Keberatan? Mohon beri tahu.';
const MAX_BUFFERED_BYTES = 16000 * 2 * 10; // ~10 detik PCM 16 kHz mono

interface FinalSeg {
  speaker?: string;
  idx?: number;
  start_ms: number;
  end_ms: number;
  text: string;
}
type Phase = 'idle' | 'starting' | 'recording' | 'paused' | 'reconnecting' | 'stopping' | 'done' | 'failed';

export default function LivePage() {
  const qc = useQueryClient();
  const usage = useQuery({ queryKey: ['usage'], queryFn: () => apiFetch<Usage>('/usage') });

  const [title, setTitle] = React.useState('');
  const [language, setLanguage] = React.useState('auto');
  const [useKb, setUseKb] = React.useState(true);
  const [consentChecked, setConsentChecked] = React.useState(false);
  const [withTab, chooseTab] = React.useState(false);
  const follow = React.useRef(true);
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

  const meterRef = React.useRef<HTMLDivElement>(null);
  const levels = React.useRef<number[]>([]);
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

  const setPhaseBoth = (p: Phase) => {
    phaseRef.current = p;
    setPhase(p);
  };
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
      setElapsed(
        Math.max(
          0,
          Math.floor((Date.now() - startedAtRef.current - pausedTotalRef.current - pausedNow) / 1000),
        ),
      );
    }, 500);
    return () => clearInterval(t);
  }, [recording]);

  React.useEffect(() => {
    const box = transcriptEndRef.current?.parentElement;
    if (box && follow.current) box.scrollTop = box.scrollHeight;
  }, [finals, partial]);

  // beforeunload saat merekam
  React.useEffect(() => {
    if (!recording) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [recording]);

  // Bersihkan saat komponen dilepas
  React.useEffect(
    () => () => {
      intentionalCloseRef.current = true;
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      try {
        wsRef.current?.close();
      } catch {
        /* abaikan */
      }
      streamsRef.current.forEach((s) => s.getTracks().forEach((t) => t.stop()));
      ctxRef.current?.close().catch(() => undefined);
    },
    [],
  );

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
      try {
        recorderRef.current.stop();
      } catch {
        /* abaikan */
      }
    }
    ctxRef.current?.close().catch(() => undefined);
    ctxRef.current = null;
  }

  async function connectWs(mid: string): Promise<WebSocket> {
    const ticket = await apiFetch<{ ticket: string; ws_url: string }>('/live/ws-ticket', {
      method: 'POST',
      body: { meeting_id: mid },
    });
    if (intentionalCloseRef.current) throw new DOMException('Cancelled', 'AbortError');
    const wsUrl = ticket.ws_url.includes('ticket=')
      ? ticket.ws_url
      : `${ticket.ws_url}${ticket.ws_url.includes('?') ? '&' : '?'}ticket=${encodeURIComponent(ticket.ticket)}`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;
    ws.binaryType = 'arraybuffer';
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => {
        ws.close();
        reject(new Error('Koneksi real-time kehabisan waktu.'));
      }, 15000);
      ws.onopen = () => {
        clearTimeout(timer);
        resolve();
      };
      ws.onerror = () => {
        clearTimeout(timer);
        reject(new Error('Koneksi real-time gagal.'));
      };
    });
    if (intentionalCloseRef.current) {
      ws.close();
      throw new DOMException('Cancelled', 'AbortError');
    }
    ws.send(
      JSON.stringify({
        type: 'start',
        meeting_id: mid,
        language,
        sample_rate: 16000,
        encoding: 'pcm_s16le',
        channels: 1,
      }),
    );
    ws.onmessage = (ev) => {
      if (typeof ev.data !== 'string') return;
      let msg: Record<string, unknown>;
      try {
        msg = JSON.parse(ev.data) as Record<string, unknown>;
      } catch {
        return;
      }
      if (msg.type === 'partial') setPartial(String(msg.text || ''));
      else if (msg.type === 'final') {
        setPartial('');
        setFinals((prev) => [
          ...prev,
          {
            speaker: typeof msg.speaker === 'string' ? msg.speaker : undefined,
            idx: typeof msg.idx === 'number' ? msg.idx : prev.length,
            start_ms: Number(msg.start_ms || 0),
            end_ms: Number(msg.end_ms || 0),
            text: String(msg.text || ''),
          },
        ]);
      } else if (msg.type === 'warning') {
        setWarning(
          friendlyMessage(
            String(msg.code || ''),
            'Transkripsi live mulai tertinggal dari suara. Teks akan menyusul.',
          ),
        );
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
      if (intentionalCloseRef.current || phaseRef.current === 'stopping' || phaseRef.current === 'done')
        return;
      if (
        phaseRef.current === 'recording' ||
        phaseRef.current === 'paused' ||
        phaseRef.current === 'reconnecting'
      ) {
        scheduleReconnect();
      }
    };
    ws.onerror = () => {
      /* onclose menangani reconnect */
    };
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
    if (intentionalCloseRef.current) return;
    const attempt = reconnectAttemptRef.current + 1;
    reconnectAttemptRef.current = attempt;
    if (attempt > 5) {
      wsFailedRef.current = true;
      setError(
        'Koneksi terputus dan tidak bisa disambung lagi setelah 5 kali percobaan. Rekaman lokal tetap berjalan — setelah selesai, unggah sebagai batch agar tetap ditranskrip.',
      );
      setPhaseBoth('recording');
      return;
    }
    const delay = [1000, 2000, 4000, 8000, 8000][attempt - 1];
    setPhaseBoth('reconnecting');
    setWarning(
      `Koneksi terputus, mencoba menyambung lagi dalam ${delay / 1000} detik (percobaan ${attempt} dari 5)…`,
    );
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
      setError(
        'Browser ini tidak mendukung rekam audio tab. Firefox dan Safari tidak mendukung audio tab lewat getDisplayMedia — pakai Chrome atau Edge, atau pilih Rekam mikrofon saja.',
      );
      return;
    }
    setPhaseBoth('starting');
    intentionalCloseRef.current = false;
    wsFailedRef.current = false;
    reconnectAttemptRef.current = 0;
    chunksRef.current = [];
    levels.current = [];
    bufferedRef.current = [];
    bufferedBytesRef.current = 0;
    try {
      // 1. Izin (harus dipicu klik pengguna) — persis Bagian 10.2.
      const streams: MediaStream[] = [];
      let display: MediaStream | null = null;
      if (withTab) {
        display = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
        if (intentionalCloseRef.current) {
          display.getTracks().forEach((t) => t.stop());
          return;
        }
        streams.push(display);
        streamsRef.current = streams;
        if (display.getAudioTracks().length === 0) {
          streams.forEach((s) => s.getTracks().forEach((t) => t.stop()));
          throw new Error('NO_TAB_AUDIO');
        }
      }
      const mic = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (intentionalCloseRef.current) {
        mic.getTracks().forEach((t) => t.stop());
        return;
      }
      streams.push(mic);
      streamsRef.current = streams;

      // 2. Buat rapat + catat persetujuan.
      const meeting = await apiFetch<{ id: string; status: string }>('/meetings', {
        method: 'POST',
        body: {
          title: title.trim() || `Rapat ${new Date().toLocaleString('id-ID')}`,
          source: 'live',
          language,
          use_kb: useKb,
        },
      });
      if (intentionalCloseRef.current) return;
      meetingIdRef.current = meeting.id;
      setMeetingId(meeting.id);
      await apiFetch('/consents', {
        method: 'POST',
        body: { kind: 'recording_notice', version: '1', meeting_id: meeting.id },
      });
      if (intentionalCloseRef.current) return;

      // 3. Graf audio: campur audio tab dan mikrofon, ubah ke PCM 16 kHz.
      const ctx = new AudioContext({ sampleRate: 16000 });
      ctxRef.current = ctx;
      if (ctx.state === 'suspended') await ctx.resume();
      await ctx.audioWorklet.addModule('/pcm-worklet.js');
      if (intentionalCloseRef.current) return;
      const mix = ctx.createGain();
      if (display) {
        ctx.createMediaStreamSource(new MediaStream(display.getAudioTracks())).connect(mix);
      }
      ctx.createMediaStreamSource(mic).connect(mix);
      const node = new AudioWorkletNode(ctx, 'pcm-worklet');
      mix.connect(node);
      // Jangan sambungkan node ke ctx.destination, agar audio tidak menggema.
      node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
        if (
          pauseStartedRef.current !== null ||
          intentionalCloseRef.current ||
          phaseRef.current === 'stopping'
        )
          return;
        const meter = meterRef.current;
        if (meter) {
          const pcm = new Int16Array(e.data);
          let sum = 0;
          for (const sample of pcm) sum += sample * sample;
          const rms = Math.sqrt(sum / Math.max(1, pcm.length)) / 32768;
          const bars = meter.children;
          levels.current.push(Math.max(0.08, Math.min(1, Math.sqrt(rms) * 3)));
          if (levels.current.length > bars.length) levels.current.shift();
          for (let i = 0; i < bars.length; i++) {
            const bar = bars[bars.length - 1 - i] as HTMLElement;
            bar.style.setProperty('--level', String(levels.current.at(-1 - i) ?? 0.08));
          }
        }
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
        recorder.ondataavailable = (e) => {
          if (e.data.size) chunksRef.current.push(e.data);
        };
        recorder.start(1000);
        recorderRef.current = recorder;
      } catch {
        recorderRef.current = null;
      }

      // Berhenti berbagi dari bilah Chrome -> hentikan sesi dengan rapi.
      const onEnded = () => {
        if (
          phaseRef.current === 'recording' ||
          phaseRef.current === 'paused' ||
          phaseRef.current === 'reconnecting'
        ) {
          setNotice('Berbagi tab dihentikan, sesi rekaman ditutup dengan rapi.');
          void stop();
        }
      };
      streams.forEach((s) =>
        s.getTracks().forEach((t) => {
          t.onended = onEnded;
        }),
      );

      // 4. WebSocket bertiket.
      try {
        await connectWs(meeting.id);
      } catch {
        wsFailedRef.current = true;
        setWarning(
          'Koneksi real-time gagal dibuka. Rekaman lokal tetap berjalan dan bisa diunggah sebagai batch setelah selesai.',
        );
      }

      if (intentionalCloseRef.current) return;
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
        setError(
          'Centang Bagikan audio tab di jendela pemilihan. Pilih tab rapatnya (bukan jendela atau seluruh layar), lalu aktifkan opsi Bagikan audio tab.',
        );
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
    try {
      wsRef.current?.send(JSON.stringify({ type: 'pause' }));
    } catch {
      /* abaikan */
    }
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
    try {
      wsRef.current?.send(JSON.stringify({ type: 'resume' }));
    } catch {
      /* abaikan */
    }
    setPhaseBoth('recording');
  }

  function finishDone() {
    intentionalCloseRef.current = true;
    if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
    try {
      wsRef.current?.close();
    } catch {
      /* abaikan */
    }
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
      try {
        recorder.stop();
      } catch {
        collect();
      }
      // Jangan menggantung bila onstop tidak terpanggil.
      setTimeout(() => {
        if (phaseRef.current === 'stopping') collect();
      }, 3000);
    } else {
      collect();
    }
  }

  async function stop() {
    if (!['recording', 'reconnecting', 'paused', 'starting'].includes(phaseRef.current)) return;
    setPhaseBoth('stopping');
    intentionalCloseRef.current = true;
    if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
    setPartial('');
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN && !wsFailedRef.current) {
      try {
        ws.send(JSON.stringify({ type: 'stop' }));
      } catch {
        /* abaikan */
      }
      // Tunggu pesan closed; bila tidak datang, tutup sendiri.
      setTimeout(() => {
        if (phaseRef.current === 'stopping') finishDone();
      }, 4000);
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
          source: 'upload',
          language,
          use_kb: useKb,
        },
      });
      const ext = fallbackBlob.type.includes('mp4') ? 'mp4' : 'webm';
      const up = await apiFetch<{ url: string; headers?: Record<string, string> }>(
        `/meetings/${meeting.id}/upload-url`,
        {
          method: 'POST',
          body: {
            filename: `rekaman-live.${ext}`,
            content_type: 'audio/' + ext,
            size_bytes: fallbackBlob.size,
          },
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
    if (c.start_ms == null) return;
    const point = c.start_ms;
    const match =
      finals.find((seg) => point >= seg.start_ms && point <= seg.end_ms) ??
      finals.find((seg) => seg.start_ms >= point);
    if (!match) {
      setNotice('Segmen ini belum tersedia di transkrip langsung.');
      return;
    }
    follow.current = false;
    setHighlightMs(match.start_ms);
    document.getElementById('line-' + match.start_ms)?.scrollIntoView({ block: 'center' });
  }
  const active = recording || phase === 'stopping';
  const settingUp = !active && phase !== 'done';
  const starting = phase === 'starting';
  return (
    <div className="stack room">
      <div>
        <h1>{settingUp ? 'Rekam langsung' : title || 'Rapat langsung'}</h1>
        {settingUp && <p className="muted mt-2">Baca transkrip dan tanya Recaps selama rapat berjalan.</p>}
      </div>
      {supported === false && (
        <Alert kind="error">
          Perekaman tidak tersedia. Gunakan browser yang mendukung mikrofon lewat HTTPS atau{' '}
          <Link className="underline" href="/app/new">
            unggah rekaman
          </Link>
          .
        </Alert>
      )}
      {error && <Alert kind="error">{error}</Alert>}
      {warning && <Alert kind="warn">{warning}</Alert>}
      {quotaWarning && <Alert kind="warn">{quotaWarning}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}
      {settingUp ? (
        <div className="studio">
          <section className="panel stack" aria-label="Kontrol rekaman">
            <Field id="live-title" label="Judul rapat">
              <input
                id="live-title"
                disabled={starting}
                className={inputCls}
                value={title}
                maxLength={200}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Rapat tanpa judul"
              />
            </Field>
            <Field id="live-language" label="Bahasa">
              <select
                id="live-language"
                disabled={starting}
                className={inputCls}
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
              >
                {LANGUAGES.map((l) => (
                  <option value={l.value} key={l.value}>
                    {l.label}
                  </option>
                ))}
              </select>
            </Field>
            <Toggle
              id="live-use-kb"
              label="Gunakan dokumen referensi"
              checked={useKb}
              disabled={starting}
              onChange={setUseKb}
            />
            <fieldset disabled={starting}>
              <legend className="mb-3">Sumber suara</legend>
              <div className="segments">
                <button aria-pressed={!withTab} onClick={() => chooseTab(false)}>
                  <Mic />
                  Mikrofon
                </button>
                <button aria-pressed={withTab} onClick={() => chooseTab(true)}>
                  <Monitor />
                  Tab + mikrofon
                </button>
              </div>
              <p className="hint mt-3">
                {withTab
                  ? 'Pilih tab rapat dan aktifkan Bagikan audio tab. Gunakan headphone agar suara tidak terekam dua kali.'
                  : 'Letakkan mikrofon dekat peserta agar suara terdengar jelas.'}
              </p>
            </fieldset>
            <details className="consent">
              <summary>Pesan untuk meminta persetujuan</summary>
              <p>{CONSENT_TEMPLATE}</p>
              <button className="text-action" onClick={copyTemplate}>
                <Copy />
                Salin pesan
              </button>
            </details>
            <label className="check">
              <input
                type="checkbox"
                checked={consentChecked}
                disabled={starting}
                onChange={(e) => setConsentChecked(e.target.checked)}
              />
              Semua peserta sudah tahu dan setuju rapat ini direkam.
            </label>
            <button
              className={btnPrimary}
              disabled={starting || !consentChecked || supported === false}
              onClick={() => start(withTab)}
            >
              <Mic />
              {starting ? 'Menyiapkan…' : 'Mulai merekam'}
            </button>
          </section>
          <aside className="studio-guide">
            <div className="guide-cast">
              <Friend index={1} size={88} />
              <Friend index={0} size={110} />
            </div>
            <h2>Saat rapat dimulai</h2>
            <p>
              Ucapan peserta akan muncul di transkrip. Begitu beberapa kalimat masuk, kamu bisa bertanya tanpa
              menghentikan rekaman.
            </p>
            <div className="sample-question">Apa yang sudah disepakati?</div>
            <div className="guide-answer">
              <Friend index={2} size={45} />
              <span>Periksa kutipan di jawaban untuk melihat bagian rapat yang dirujuk.</span>
            </div>
          </aside>
        </div>
      ) : (
        <>
          {active && (
            <div className="deck capture-bar">
              <div className="row">
                <i className="signal" data-on={phase === 'recording'} />
                <span role="status">
                  {phase === 'paused'
                    ? 'Dijeda'
                    : phase === 'reconnecting'
                      ? 'Menyambung ulang…'
                      : phase === 'stopping'
                        ? 'Mengakhiri…'
                        : 'Merekam'}
                </span>
              </div>
              <time>{formatTimer(elapsed)}</time>
              <div className="mic-level" ref={meterRef} aria-hidden>
                {Array.from({ length: 56 }, (_, i) => (
                  <i key={i} />
                ))}
              </div>
              <div className="row">
                <button
                  className={btnSecondary}
                  disabled={phase === 'stopping'}
                  onClick={phase === 'paused' ? resume : pause}
                >
                  {phase === 'paused' ? (
                    <>
                      <Play />
                      Lanjut
                    </>
                  ) : (
                    <>
                      <Pause />
                      Jeda
                    </>
                  )}
                </button>
                <button className={btnDanger} disabled={phase === 'stopping'} onClick={stop}>
                  <Square />
                  Selesai
                </button>
              </div>
            </div>
          )}
          {phase === 'done' && (
            <section className={cardCls + ' stack'}>
              <div className="spread">
                <h2>Rekaman selesai</h2>
                {meetingId && (
                  <Link className={btnPrimary} href={'/app/m/' + meetingId}>
                    Buka detail rapat
                  </Link>
                )}
              </div>
              {fallbackBlob && (
                <Alert kind="warn">
                  Koneksi langsung sempat terputus. Unggah salinan lokal untuk diproses.
                  {fallbackPct !== null ? (
                    <ProgressBar pct={fallbackPct} label="Mengunggah" />
                  ) : (
                    <button className={btnSecondary + ' mt-3'} onClick={uploadFallback}>
                      Unggah salinan
                    </button>
                  )}
                </Alert>
              )}
              <button
                className={btnSecondary}
                onClick={() => {
                  setPhaseBoth('idle');
                  setTitle('');
                  setFinals([]);
                  setElapsed(0);
                  setMeetingId(null);
                  meetingIdRef.current = null;
                  setConsentChecked(false);
                  setHighlightMs(null);
                  setWarning(null);
                  setNotice(null);
                  follow.current = true;
                }}
              >
                Rekam rapat lain
              </button>
            </section>
          )}
          <MeetingSurface className="meeting-surface">
            <section className="conversation">
              <h2 className="spread">
                <span>
                  <i className="live-dot" /> Transkrip langsung
                </span>
                <button
                  className="text-action"
                  onClick={() => {
                    follow.current = true;
                    setHighlightMs(null);
                    const box = transcriptEndRef.current?.parentElement;
                    if (box) box.scrollTop = box.scrollHeight;
                  }}
                >
                  Ke terbaru
                </button>
              </h2>
              <div
                role="log"
                tabIndex={0}
                aria-label="Transkrip langsung"
                className="transcript"
                onScroll={(e) => {
                  const el = e.currentTarget;
                  follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 38;
                }}
              >
                {!finals.length && !partial && (
                  <p className="muted">{active ? 'Menunggu suara…' : 'Tidak ada transkrip langsung.'}</p>
                )}
                {finals.map((seg, i) => (
                  <Utterance
                    key={i}
                    id={'line-' + seg.start_ms}
                    index={i}
                    time={formatMs(seg.start_ms)}
                    speaker={seg.speaker}
                    matched={highlightMs === seg.start_ms}
                  >
                    {seg.text}
                  </Utterance>
                ))}
                {partial && <p className="muted italic">{partial}…</p>}
                <div ref={transcriptEndRef} />
              </div>
              <div className="source-line">
                <span>{withTab ? 'Tab + mikrofon' : 'Mikrofon'}</span>
                <time>{formatTimer(elapsed)}</time>
              </div>
            </section>
            <section className="dialogue">
              <h2>Tanya Recaps</h2>
              {meetingId && (
                <AskBox
                  endpoint={'/meetings/' + meetingId + '/ask'}
                  mode={phase === 'done' ? 'post' : 'live'}
                  useKbDefault={useKb}
                  showKbToggle={useKb}
                  placeholder="Apa yang perlu saya jawab?"
                  onCitation={onCitation}
                />
              )}
            </section>
          </MeetingSurface>
        </>
      )}
    </div>
  );
}
