'use client';
import { Friend } from '@/components/Cast';
import { RoomHeading } from '@/components/RoomHeading';

import React from 'react';
import { Upload, FileAudio, Check, X, LockKeyhole } from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, putFileWithProgress } from '@/lib/api';
import { errorCodeOf, messageForError } from '@/lib/errors';
import { formatBytes, LANGUAGES } from '@/lib/format';
import type { Meeting, Usage } from '@/lib/types';
import QuotaBanner from '@/components/QuotaBanner';
import { Alert, btnPrimary, btnSecondary, Field, inputCls, ProgressBar, Toggle } from '@/components/ui';

const ACCEPT =
  '.mp3,.m4a,.wav,.mp4,.webm,audio/mpeg,audio/mp4,audio/wav,audio/x-wav,audio/webm,video/mp4,video/webm';
const types: Record<string, string> = {
  mp3: 'audio/mpeg',
  m4a: 'audio/mp4',
  wav: 'audio/wav',
  mp4: 'video/mp4',
  webm: 'audio/webm',
};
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
    if (!f) return;
    setError(null);
    setPhase('idle');
    setMeetingId(null);
    // An invalid replacement must never leave a previous recording ready to send.
    const fileTitle = (name: string) => name.replace(/\.[^.]+$/, '').slice(0, 200);
    const automatic = !title || (file && title === fileTitle(file.name));
    setFile(null);
    if (automatic) setTitle('');
    const ext = f.name.split('.').pop()?.toLowerCase() || '';
    if (!Object.hasOwn(types, ext)) {
      setError(
        'Format file ini belum didukung. Pakai mp3, m4a, wav, mp4, atau webm. (kode: unsupported_format)',
      );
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
    if (automatic) setTitle(fileTitle(f.name));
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
    return () => {
      cancelled = true;
    };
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
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [phase, meetingId, qc]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file || locked) return;
    if (quotaFull) {
      setError('Kuota Recaps habis. Buka rekaman di Mode Privat atau lihat paket Plus.');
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
          body: {
            filename: file.name,
            content_type:
              file.type === 'video/webm' || file.type === 'audio/mp4'
                ? file.type
                : types[file.name.split('.').pop()!.toLowerCase()],
            size_bytes: file.size,
          },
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
          ? 'Kuota Recaps habis. Buka rekaman di Mode Privat atau lihat paket Plus.'
          : `Gagal memproses file ini. Coba lagi atau hubungi kami — ${messageForError(err)}`,
      );
    }
  }

  const busy = phase === 'uploading' || phase === 'processing';
  const locked = busy || phase === 'done';

  return (
    <div className="stack room setup">
      <RoomHeading
        room="upload"
        uploading={phase === 'uploading'}
        title="Unggah rekaman"
        description="Buat transkrip dan ringkasan dari file audio atau video."
      />
      {usage.data && <QuotaBanner usage={usage.data} />}
      {error && <Alert kind="error">{error}</Alert>}
      <form className="panel stack studio upload-form" onSubmit={submit}>
        <input
          ref={fileInputRef}
          aria-label="File rekaman"
          hidden
          disabled={locked}
          type="file"
          accept={ACCEPT}
          onChange={(e) => {
            pickFile(e.target.files?.[0] || null);
            e.target.value = '';
          }}
        />

        <div className="file-slot" data-filled={!!file}>
          <button
            type="button"
            className={file ? 'file-choice' : 'dropzone'}
            disabled={locked}
            data-over={dragOver}
            aria-label={
              file ? (locked ? file.name : 'Ganti file ' + file.name) : 'Pilih file audio atau video'
            }
            aria-describedby={file ? undefined : 'audio-formats'}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              if (!locked) setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              if (!locked) pickFile(e.dataTransfer.files[0] ?? null);
            }}
          >
            {file ? (
              <>
                <FileAudio aria-hidden="true" />
                <span>
                  <strong title={file.name}>{file.name}</strong>
                  <small>{formatBytes(file.size)}</small>
                </span>
                {!locked && <span>Ganti file</span>}
              </>
            ) : (
              <>
                <span className="guide-cast" aria-hidden="true">
                  <Friend index={0} size={82} />
                  <Friend index={1} size={82} />
                  <Friend index={2} size={82} />
                </span>
                <strong>{dragOver ? 'Lepaskan untuk memilih' : 'Tarik rekaman ke sini'}</strong>
                <span id="audio-formats">MP3, M4A, WAV, MP4, WebM · Maks. 500 MB</span>
                <span className={btnPrimary}>
                  <Upload />
                  Pilih file
                </span>
              </>
            )}
          </button>
          {file && !locked && (
            <button
              type="button"
              className="icon-button"
              aria-label="Hapus pilihan file"
              onClick={() => {
                setFile(null);
                setTitle('');
                setError(null);
                setPhase('idle');
                setMeetingId(null);
              }}
            >
              <X size={17} />
            </button>
          )}
        </div>
        {!file ? (
          <p className="local-option hint">
            <LockKeyhole size={15} />
            <span>
              Ingin menyimpan rekaman di perangkat ini?{' '}
              <Link className="underline" href="/app/private">
                Buka Mode Privat
              </Link>
            </span>
          </p>
        ) : (
          <>
            {!locked && (
              <div className="stack appear">
                <div className="studio-fields">
                  <Field id="title" label="Judul rapat">
                    <input
                      id="title"
                      className={inputCls}
                      maxLength={200}
                      value={title}
                      placeholder="Rapat tanpa judul"
                      onChange={(e) => setTitle(e.target.value)}
                    />
                  </Field>
                  <Field id="language" label="Bahasa">
                    <select
                      id="language"
                      className={inputCls}
                      value={language}
                      onChange={(e) => setLanguage(e.target.value)}
                    >
                      {LANGUAGES.map((l) => (
                        <option key={l.value} value={l.value}>
                          {l.label}
                        </option>
                      ))}
                    </select>
                  </Field>
                </div>
                <Toggle id="use-kb" label="Gunakan dokumen referensi" checked={useKb} onChange={setUseKb} />

                <p className="hint">
                  Pastikan peserta menyetujui perekaman ini. Atur penyimpanan audio di{' '}
                  <Link href="/app/settings" className="underline">
                    Pengaturan
                  </Link>
                  .
                </p>
              </div>
            )}
            {phase === 'uploading' && <ProgressBar pct={uploadPct} label="Mengunggah" />}
            {phase === 'processing' && (
              <Alert>
                <div className="row">
                  <i className="spinner" />
                  {stageText}…
                </div>
                Kamu bisa menutup halaman ini.
              </Alert>
            )}
            {phase === 'done' && (
              <Alert kind="success">
                <div className="row">
                  <Check />
                  Catatan rapatmu sudah siap.
                </div>
              </Alert>
            )}
            {meetingId && (phase === 'done' || phase === 'processing') ? (
              <button
                type="button"
                className={btnSecondary}
                onClick={() => router.push('/app/m/' + meetingId)}
              >
                Buka rapat
              </button>
            ) : (
              <button type="submit" className={btnPrimary} disabled={busy || quotaFull}>
                <Upload />
                {busy ? 'Mengunggah…' : 'Unggah dan proses'}
              </button>
            )}
          </>
        )}
      </form>
    </div>
  );
}
