'use client';

import React from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, putFileWithProgress } from '@/lib/api';
import { errorCodeOf, messageForError } from '@/lib/errors';
import { formatBytes, LANGUAGES } from '@/lib/format';
import type { Meeting, Usage } from '@/lib/types';
import QuotaBanner from '@/components/QuotaBanner';
import { Alert, btnPrimary, btnSecondary, cardCls, Field, inputCls, ProgressBar, Toggle } from '@/components/ui';

const ACCEPT = '.mp3,.m4a,.wav,.mp4,.webm,audio/mpeg,audio/mp4,audio/wav,audio/x-wav,audio/webm,video/mp4,video/webm';
const OK_EXT = ['mp3', 'm4a', 'wav', 'mp4', 'webm'];
const MAX_BYTES = 500 * 1024 * 1024;

type Phase = 'idle' | 'uploading' | 'processing' | 'done' | 'failed';

export default function UploadPage() {
  return (
    <Suspense fallback={null}>
      <UploadForm />
    </Suspense>
  );
}

function UploadForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const qc = useQueryClient();
  const usage = useQuery({ queryKey: ['usage'], queryFn: () => apiFetch<Usage>('/usage') });
  const [file, setFile] = React.useState<File | null>(null);
  const [title, setTitle] = React.useState('');
  const [language, setLanguage] = React.useState('auto');
  const [useKb, setUseKb] = React.useState(true);
  const [dragOver, setDragOver] = React.useState(false);
  const [phase, setPhase] = React.useState<Phase>('idle');
  const [uploadPct, setUploadPct] = React.useState(0);
  const [meetingId, setMeetingId] = React.useState<string | null>(null);
  const [stageText, setStageText] = React.useState('Mentranskripsi');
  const [error, setError] = React.useState<string | null>(null);
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  const quotaFull = usage.data
    ? usage.data.minutes_limit > 0 && usage.data.minutes_used >= usage.data.minutes_limit
    : false;

  function pickFile(f: File | null) {
    setError(null);
    if (!f) { setFile(null); return; }
    const ext = f.name.split('.').pop()?.toLowerCase() || '';
    if (!OK_EXT.includes(ext)) {
      setError('Format file ini belum didukung. Pakai mp3, m4a, wav, mp4, atau webm. (kode: unsupported_format)');
      return;
    }
    if (f.size > MAX_BYTES) {
      setError('File terlalu besar (maksimal 500 MB). (kode: file_too_large)');
      return;
    }
    if (f.size === 0) {
      setError('File ini kosong. Pilih file lain.');
      return;
    }
    setFile(f);
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, ''));
  }


  // Share target PWA: service worker menyimpan file bagikan ke Cache
  // Storage; ambil sekali di sini lalu hapus dari cache.
  const shareParam = searchParams.get('share');
  React.useEffect(() => {
    if (!shareParam) return;
    if (shareParam === 'manual' || shareParam === 'kosong') {
      setError('File bagikan tidak terbawa. Pilih file-nya manual di bawah ini.');
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const cache = await caches.open('recaps-share');
        const res = await cache.match('/shared-audio');
        if (!res) {
          if (!cancelled) setError('File bagikan tidak ditemukan. Pilih file-nya manual di bawah ini.');
          return;
        }
        const blob = await res.blob();
        const name = decodeURIComponent(res.headers.get('X-Recaps-Filename') || 'rekaman-bagikan.webm');
        await cache.delete('/shared-audio');
        if (!cancelled) pickFile(new File([blob], name, { type: blob.type }));
      } catch {
        if (!cancelled) setError('File bagikan gagal dibaca. Pilih file-nya manual di bawah ini.');
      }
    })();
    return () => { cancelled = true; };
    // pickFile stabil untuk pemakaian sekali ini
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shareParam]);

  // Polling status tiap 3 detik sampai done/failed (Bagian 12.2).
  React.useEffect(() => {
    if (phase !== 'processing' || !meetingId) return;
    let cancelled = false;
    const tick = async () => {
      try {
        const m = await apiFetch<Meeting>(`/meetings/${meetingId}`);
        if (cancelled) return;
        if (m.stage === 'summarizing') setStageText('Membuat ringkasan');
        else if (m.status === 'queued') setStageText('Mengantre untuk ditranskripsi');
        else setStageText('Mentranskripsi');
        if (m.status === 'done') {
          setPhase('done');
          qc.invalidateQueries({ queryKey: ['meetings'] });
          qc.invalidateQueries({ queryKey: ['usage'] });
        } else if (m.status === 'failed') {
          setPhase('failed');
          setError(
            `Gagal memproses file ini. Coba lagi atau hubungi kami (kode: ${m.error_code || 'internal_error'})`,
          );
        }
      } catch {
        /* polling berikutnya mencoba lagi */
      }
    };
    tick();
    const timer = setInterval(tick, 3000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [phase, meetingId, qc]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file || phase === 'uploading' || phase === 'processing') return;
    if (quotaFull) {
      setError('Kuota bulan ini habis. Kuota direset tanggal 1. Lihat paket Plus. (kode: quota_exceeded)');
      return;
    }
    setError(null);
    setPhase('uploading');
    setUploadPct(0);
    try {
      const meeting = await apiFetch<{ id: string; status: string }>('/meetings', {
        method: 'POST',
        body: { title: title.trim() || 'Rapat tanpa judul', source: 'upload', language, use_kb: useKb },
      });
      setMeetingId(meeting.id);
      const up = await apiFetch<{ url: string; headers?: Record<string, string>; expires_in?: number }>(
        `/meetings/${meeting.id}/upload-url`,
        {
          method: 'POST',
          body: { filename: file.name, content_type: file.type || 'application/octet-stream', size_bytes: file.size },
        },
      );
      await putFileWithProgress(up.url, file, up.headers, setUploadPct);
      await apiFetch(`/meetings/${meeting.id}/complete-upload`, { method: 'POST', body: {} });
      setPhase('processing');
      setStageText('Mentranskripsi');
    } catch (err) {
      setPhase('failed');
      const code = errorCodeOf(err);
      setError(
        code === 'quota_exceeded'
          ? 'Kuota bulan ini habis. Kuota direset tanggal 1. Lihat paket Plus. (kode: quota_exceeded)'
          : `Gagal memproses file ini. Coba lagi atau hubungi kami — ${messageForError(err)}`,
      );
    }
  }

  const busy = phase === 'uploading' || phase === 'processing';

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Upload rekaman</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
          Audio atau video (mp3, m4a, wav, mp4, webm). Diproses di latar belakang;
          kamu boleh meninggalkan halaman ini dan membuka rapatnya dari dashboard.
        </p>
      </div>

      {usage.data ? <QuotaBanner usage={usage.data} /> : null}
      {error ? <Alert kind="error">{error}</Alert> : null}
      {phase === 'done' && meetingId ? (
        <Alert kind="success">
          Selesai. Transkrip dan ringkasan sudah siap.{' '}
          <Link href={`/app/m/${meetingId}`} className="font-medium underline underline-offset-2">Buka rapat</Link>
        </Alert>
      ) : null}

      <form onSubmit={submit} className={`${cardCls} space-y-5`}>
        <div
          role="button" tabIndex={0}
          aria-label="Area tarik dan lepas file. Tekan Enter untuk memilih file."
          onClick={() => fileInputRef.current?.click()}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInputRef.current?.click(); } }}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            pickFile(e.dataTransfer.files?.[0] || null);
          }}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition-colors focus-visible:outline-2 focus-visible:outline-teal-600 ${dragOver ? 'border-teal-600 bg-teal-50 dark:bg-teal-950/40' : 'border-zinc-300 dark:border-zinc-600'}`}
        >
          <p className="font-medium">Tarik file audio atau video ke sini, atau pilih dari perangkat.</p>
          <p className="mt-1 text-sm text-zinc-500">mp3, m4a, wav, mp4, webm · maksimal 500 MB</p>
          {file ? (
            <p className="mt-3 text-sm">
              <span className="font-medium">{file.name}</span> · {formatBytes(file.size)}
            </p>
          ) : null}
        </div>
        <input ref={fileInputRef} id="file" type="file" accept={ACCEPT} className="sr-only"
          aria-label="Pilih file audio atau video"
          onChange={(e) => pickFile(e.target.files?.[0] || null)} />

        <Field id="title" label="Judul rapat">
          <input id="title" className={inputCls} value={title} maxLength={200}
            onChange={(e) => setTitle(e.target.value)} placeholder="Rapat tanpa judul" />
        </Field>

        <Field id="language" label="Bahasa">
          <select id="language" className={inputCls} value={language}
            onChange={(e) => setLanguage(e.target.value)}>
            {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
          </select>
        </Field>

        <Toggle id="use-kb" label="Pakai knowledge base saya" checked={useKb} onChange={setUseKb} />

        {phase === 'uploading' ? <ProgressBar pct={uploadPct} label="Mengunggah" /> : null}
        {phase === 'processing' ? (
          <div role="status" aria-live="polite" className="space-y-2 text-sm">
            <p className="flex items-center gap-2">
              <span aria-hidden className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-300 border-t-teal-700" />
              {stageText}… Status diperiksa tiap 3 detik.
            </p>
            <ol className="flex flex-wrap gap-x-4 gap-y-1 text-zinc-500">
              <li>✓ Mengunggah</li>
              <li className={stageText === 'Membuat ringkasan' ? '' : 'font-medium text-zinc-800 dark:text-zinc-100'}>
                {stageText === 'Membuat ringkasan' ? '✓' : '…'} Mentranskripsi
              </li>
              <li className={stageText === 'Membuat ringkasan' ? 'font-medium text-zinc-800 dark:text-zinc-100' : ''}>
                … Membuat ringkasan
              </li>
            </ol>
            {meetingId ? (
              <Link href={`/app/m/${meetingId}`} className="inline-block font-medium text-teal-800 underline underline-offset-2 dark:text-teal-200">
                Buka halaman rapat sambil menunggu
              </Link>
            ) : null}
          </div>
        ) : null}

        <div className="flex flex-wrap gap-3">
          <button type="submit" disabled={!file || busy || quotaFull} className={btnPrimary}>
            {phase === 'uploading' ? 'Mengunggah…' : phase === 'processing' ? 'Memproses…' : 'Upload dan proses'}
          </button>
          {phase === 'done' && meetingId ? (
            <button type="button" className={btnSecondary} onClick={() => router.push(`/app/m/${meetingId}`)}>
              Buka rapat
            </button>
          ) : null}
          {phase === 'failed' ? (
            <button type="button" className={btnSecondary}
              onClick={() => { setPhase('idle'); setError(null); }}>
              Coba lagi
            </button>
          ) : null}
        </div>
        {quotaFull ? (
          <p className="text-sm text-red-700 dark:text-red-300">
            Kuota bulan ini habis. Kuota direset tanggal 1.{' '}
            <Link href="/app/usage" className="font-medium underline underline-offset-2">Lihat paket Plus</Link>
          </p>
        ) : null}
      </form>

      <p className="text-sm text-zinc-500">
        Pastikan peserta rapat tahu rekaman ini dibuat. Audio dihapus otomatis setelah transkrip jadi,
        kecuali kamu mengubahnya di <Link href="/app/settings" className="underline underline-offset-2">Pengaturan</Link>.
      </p>
    </div>
  );
}
