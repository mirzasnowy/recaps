'use client';

import React from 'react';
import Link from 'next/link';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, downloadBlob } from '@/lib/api';
import { ApiError, messageForError } from '@/lib/errors';
import { formatDate, formatDuration, formatMs, statusLabel } from '@/lib/format';
import { Markdown } from '@/lib/markdown';
import type { Citation, Meeting, Segment, Summary } from '@/lib/types';
import AskBox from '@/components/AskBox';
import {
  Alert, Badge, btnPrimary, btnSecondary, cardCls, ConfirmDialog, EmptyState, ErrorState,
  inputCls, Skeleton, Spinner,
} from '@/components/ui';

const TABS = [
  { id: 'ringkasan', label: 'Ringkasan' },
  { id: 'transkrip', label: 'Transkrip' },
  { id: 'tanya', label: 'Tanya' },
  { id: 'aksi', label: 'Aksi' },
] as const;
type TabId = (typeof TABS)[number]['id'];

function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function MeetingDetailInner() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const router = useRouter();
  const searchParams = useSearchParams();
  const qc = useQueryClient();
  const initialTab = (TABS.some((t) => t.id === searchParams.get('tab'))
    ? searchParams.get('tab') : 'ringkasan') as TabId;
  const [tab, setTab] = React.useState<TabId>(initialTab);
  const [highlightIdx, setHighlightIdx] = React.useState<number | null>(null);
  const [editingIdx, setEditingIdx] = React.useState<number | null>(null);
  const [editText, setEditText] = React.useState('');
  const [titleDraft, setTitleDraft] = React.useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = React.useState(false);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const [checked, setChecked] = React.useState<Record<number, boolean>>({});
  const audioRef = React.useRef<HTMLAudioElement>(null);
  const segmentRefs = React.useRef<Map<number, HTMLElement>>(new Map());

  const meeting = useQuery({
    queryKey: ['meeting', id],
    queryFn: () => apiFetch<Meeting>(`/meetings/${id}`),
    refetchInterval: (q) => {
      const m = q.state.data;
      return m && !['done', 'failed'].includes(m.status) ? 3000 : false;
    },
  });
  const done = meeting.data?.status === 'done';
  const transcript = useQuery({
    queryKey: ['transcript', id],
    queryFn: () => apiFetch<{ segments: Segment[] }>(`/meetings/${id}/transcript`),
    enabled: !!meeting.data && meeting.data.status !== 'failed',
    refetchInterval: done ? false : 3000,
  });
  const summary = useQuery({
    queryKey: ['summary', id],
    queryFn: () => apiFetch<Summary>(`/meetings/${id}/summary`),
    enabled: !!done,
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 2,
  });

  const segments = transcript.data?.segments || [];
  const actionItems = summary.data?.action_items || [];

  // Checklist Aksi persisten per rapat (localStorage).
  React.useEffect(() => {
    try {
      const raw = localStorage.getItem(`recaps-actions-${id}`);
      if (raw) setChecked(JSON.parse(raw) as Record<number, boolean>);
    } catch { /* abaikan */ }
  }, [id]);
  function toggleAction(i: number, value: boolean) {
    setChecked((prev) => {
      const next = { ...prev, [i]: value };
      try { localStorage.setItem(`recaps-actions-${id}`, JSON.stringify(next)); } catch { /* abaikan */ }
      return next;
    });
  }

  const renameMut = useMutation({
    mutationFn: (title: string) => apiFetch(`/meetings/${id}`, { method: 'PATCH', body: { title } }),
    onSuccess: () => { setTitleDraft(null); qc.invalidateQueries({ queryKey: ['meeting', id] }); qc.invalidateQueries({ queryKey: ['meetings'] }); },
    onError: (err) => setActionError(messageForError(err)),
  });
  const deleteMut = useMutation({
    mutationFn: () => apiFetch(`/meetings/${id}`, { method: 'DELETE' }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['meetings'] }); router.replace('/app'); },
    onError: (err) => setActionError(messageForError(err)),
  });
  const editMut = useMutation({
    mutationFn: ({ idx, text }: { idx: number; text: string }) =>
      apiFetch(`/meetings/${id}/segments/${idx}`, { method: 'PATCH', body: { text } }),
    onSuccess: () => { setEditingIdx(null); qc.invalidateQueries({ queryKey: ['transcript', id] }); },
    onError: (err) => setActionError(messageForError(err)),
  });

  function seekToMs(ms: number, segIdx?: number) {
    const idx = segIdx ?? segments.find((s) => ms >= s.start_ms && ms <= s.end_ms)?.idx
      ?? segments.reduce<number | null>((best, s) =>
        best === null || Math.abs(s.start_ms - ms) < Math.abs((segments.find((x) => x.idx === best)?.start_ms ?? 0) - ms) ? s.idx : best, null);
    if (idx != null) {
      setHighlightIdx(idx);
      requestAnimationFrame(() => {
        segmentRefs.current.get(idx)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    }
    const audio = audioRef.current;
    if (audio && meeting.data?.audio_url) {
      audio.currentTime = ms / 1000;
      audio.play().catch(() => { /* pengguna bisa menekan play sendiri */ });
    }
  }

  function onCitation(c: Citation) {
    if (c.type === 'document' || c.filename) {
      setNotice(`Sumber dari dokumen: ${c.filename || 'dokumen'}${c.page ? `, halaman ${c.page}` : ''}. Buka di Knowledge base untuk melihatnya.`);
      return;
    }
    if (c.start_ms != null) {
      setTab('transkrip');
      setTimeout(() => seekToMs(c.start_ms as number), 50);
      if (!meeting.data?.audio_url) {
        setNotice('Audio sudah dihapus sesuai pengaturan retensi, jadi yang ditampilkan hanya teks transkripnya.');
      }
    }
  }

  function transcriptText(): string {
    return segments
      .map((s) => `[${formatMs(s.start_ms)}] ${s.speaker ? `${s.speaker}: ` : ''}${s.text}`)
      .join('\n');
  }

  async function copyTranscript() {
    try {
      await navigator.clipboard.writeText(transcriptText());
      setNotice('Transkrip tersalin.');
    } catch {
      setActionError('Gagal menyalin. Browser menolak akses clipboard.');
    }
  }

  function exportFile(kind: 'txt' | 'md' | 'pdf') {
    const title = meeting.data?.title || 'Rapat';
    if (kind === 'pdf') {
      const win = window.open('', '_blank');
      if (!win) { setActionError('Jendela cetak diblokir browser. Izinkan pop-up, lalu coba lagi.'); return; }
      const rows = segments.map((s) =>
        `<p><strong>[${escapeHtml(formatMs(s.start_ms))}]</strong> ${s.speaker ? `<em>${escapeHtml(s.speaker)}:</em> ` : ''}${escapeHtml(s.text)}</p>`).join('');
      const summaryHtml = summary.data?.summary_md
        ? `<h2>Ringkasan</h2><pre style="white-space:pre-wrap;font-family:inherit">${escapeHtml(summary.data.summary_md)}</pre>` : '';
      win.document.write(
        `<!doctype html><html lang="id"><head><meta charset="utf-8"><title>${escapeHtml(title)} — Recaps</title>` +
        `<style>body{font-family:system-ui,sans-serif;max-width:44rem;margin:2rem auto;padding:0 1rem;line-height:1.6}h1{font-size:1.4rem}</style></head>` +
        `<body><h1>${escapeHtml(title)}</h1>${summaryHtml}<h2>Transkrip</h2>${rows}` +
        `<p style="color:#666;font-size:.85rem">Diekspor dari Recaps. Jawaban dan ringkasan AI bisa keliru.</p></body></html>`,
      );
      win.document.close();
      win.focus();
      setTimeout(() => win.print(), 300);
      return;
    }
    const body = kind === 'md'
      ? `# ${title}\n\n${summary.data?.summary_md ? `## Ringkasan\n\n${summary.data.summary_md}\n\n` : ''}## Transkrip\n\n${segments.map((s) => `- **[${formatMs(s.start_ms)}]** ${s.speaker ? `*${s.speaker}:* ` : ''}${s.text}`).join('\n')}\n`
      : `${title}\n\n${transcriptText()}\n`;
    downloadBlob(new Blob([body], { type: 'text/plain;charset=utf-8' }),
      `${title.replace(/[^\w\- ]+/g, '').trim() || 'rapat'}.${kind}`);
  }

  if (meeting.isPending) return <Skeleton rows={5} />;
  if (meeting.isError) return <ErrorState error={meeting.error} onRetry={() => meeting.refetch()} />;
  const m = meeting.data;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/app" className="text-sm text-teal-800 underline underline-offset-2 dark:text-teal-200">
          ← Semua rapat
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            {titleDraft !== null ? (
              <form className="flex max-w-xl gap-2"
                onSubmit={(e) => { e.preventDefault(); if (titleDraft.trim()) renameMut.mutate(titleDraft.trim()); }}>
                <label htmlFor="rename" className="sr-only">Judul rapat</label>
                <input id="rename" className={inputCls} value={titleDraft} autoFocus maxLength={200}
                  onChange={(e) => setTitleDraft(e.target.value)} />
                <button type="submit" className={btnPrimary} disabled={renameMut.isPending}>Simpan</button>
                <button type="button" className={btnSecondary} onClick={() => setTitleDraft(null)}>Batal</button>
              </form>
            ) : (
              <h1 className="text-2xl font-semibold">{m.title || 'Rapat tanpa judul'}</h1>
            )}
            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-zinc-500">
              <span>{formatDate(m.created_at)} · {formatDuration(m.duration_sec)} · {m.source === 'live' ? 'Rekam langsung' : 'Upload'}</span>
              <Badge tone={(m.mode || 'cloud') === 'private' ? 'amber' : 'teal'}>
                {(m.mode || 'cloud') === 'private' ? 'Privat' : 'Cloud'}
              </Badge>
              <Badge tone={m.status === 'done' ? 'teal' : m.status === 'failed' ? 'red' : 'amber'}>
                {statusLabel(m.status)}
              </Badge>
            </p>
          </div>
          <div className="no-print flex gap-2">
            <button type="button" className={btnSecondary} onClick={() => setTitleDraft(m.title)}>
              Ubah judul
            </button>
            <button type="button"
              className="rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-red-600 dark:border-red-800 dark:text-red-300 dark:hover:bg-red-950"
              onClick={() => setConfirmDelete(true)}>
              Hapus rapat
            </button>
          </div>
        </div>
      </div>

      {notice ? <Alert kind="info">{notice}</Alert> : null}
      {actionError ? <Alert kind="error">{actionError}</Alert> : null}

      {m.status !== 'done' && m.status !== 'failed' ? (
        <Alert kind="info">
          <span className="flex items-center gap-2">
            <span aria-hidden className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-300 border-t-teal-700" />
            {m.stage === 'summarizing' ? 'Membuat ringkasan…' : m.status === 'queued' ? 'Mengantre untuk ditranskripsi…' : 'Mentranskripsi…'}
            {' '}Halaman ini memperbarui diri tiap 3 detik.
          </span>
        </Alert>
      ) : null}
      {m.status === 'failed' ? (
        <Alert kind="error">
          Gagal memproses file ini. Coba lagi atau hubungi kami (kode: {m.error_code || 'internal_error'}).{' '}
          <Link href="/app/new" className="font-medium underline underline-offset-2">Upload ulang</Link>
        </Alert>
      ) : null}

      {m.audio_url ? (
        <div className={`${cardCls} no-print !p-4`}>
          <label htmlFor="audio-player" className="mb-2 block text-sm font-medium">Audio rapat</label>
          <audio id="audio-player" ref={audioRef} controls src={m.audio_url} className="w-full" preload="metadata" />
          <p className="mt-1 text-xs text-zinc-500">Klik segmen transkrip atau sitasi untuk lompat ke bagian audio itu.</p>
        </div>
      ) : done ? (
        <Alert kind="info">
          Audio sudah dihapus sesuai pengaturan retensi. Transkrip, ringkasan, dan tanya jawab tetap tersedia;
          klik segmen hanya menyorot teksnya.
        </Alert>
      ) : null}

      <div className="no-print flex flex-wrap gap-1 border-b border-zinc-200 dark:border-zinc-800" role="tablist" aria-label="Detail rapat">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`rounded-t-lg px-4 py-2 text-sm focus-visible:outline-2 focus-visible:outline-teal-600 ${tab === t.id ? 'border-b-2 border-teal-700 font-semibold text-teal-900 dark:text-teal-100' : 'text-zinc-600 hover:bg-zinc-50 dark:text-zinc-300 dark:hover:bg-zinc-800'}`}>
            {t.label}
            {t.id === 'aksi' && actionItems.length ? ` (${actionItems.length})` : ''}
          </button>
        ))}
      </div>

      {tab === 'ringkasan' ? (
        <section role="tabpanel" aria-label="Ringkasan" className={cardCls}>
          {!done ? <Spinner label="Ringkasan dibuat setelah transkrip selesai…" /> : null}
          {done && summary.isPending ? <Skeleton rows={4} /> : null}
          {done && summary.isError ? (
            summary.error instanceof ApiError && summary.error.status === 404 ? (
              <EmptyState>Ringkasan belum tersedia untuk rapat ini.</EmptyState>
            ) : <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
          ) : null}
          {summary.data ? (
            summary.data.summary_md.trim() ? (
              <Markdown text={summary.data.summary_md} onCitation={(ref) => {
                const c: Citation = { ref, type: 'transcript' };
                const match = ref.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
                if (match) {
                  c.start_ms = match[3]
                    ? ((Number(match[1]) * 60 + Number(match[2])) * 60 + Number(match[3])) * 1000
                    : (Number(match[1]) * 60 + Number(match[2])) * 1000;
                  onCitation(c);
                }
              }} />
            ) : <EmptyState>Rapat terlalu singkat untuk diringkas.</EmptyState>
          ) : null}
          <p className="mt-5 text-xs text-zinc-500">
            Ringkasan dibuat AI dan bisa keliru. Periksa transkrip asli untuk hal penting.
          </p>
        </section>
      ) : null}

      {tab === 'transkrip' ? (
        <section role="tabpanel" aria-label="Transkrip" className="space-y-4">
          <div className="no-print flex flex-wrap gap-2">
            <button type="button" className={btnSecondary} onClick={copyTranscript} disabled={!segments.length}>
              Salin
            </button>
            <span className="flex items-center gap-1 text-sm">
              <span className="text-zinc-500">Ekspor:</span>
              <button type="button" className={btnSecondary} onClick={() => exportFile('txt')} disabled={!segments.length}>TXT</button>
              <button type="button" className={btnSecondary} onClick={() => exportFile('md')} disabled={!segments.length}>MD</button>
              <button type="button" className={btnSecondary} onClick={() => exportFile('pdf')} disabled={!segments.length}>PDF</button>
            </span>
          </div>
          {transcript.isPending ? <Skeleton rows={5} /> : null}
          {transcript.isError ? <ErrorState error={transcript.error} onRetry={() => transcript.refetch()} /> : null}
          {transcript.data && segments.length === 0 ? (
            <EmptyState>
              {done ? 'Transkrip kosong. Mungkin rekamannya tidak berisi suara yang jelas.' : 'Transkrip sedang dibuat…'}
            </EmptyState>
          ) : null}
          <ol className="space-y-2">
            {segments.map((s) => (
              <li key={s.idx}
                ref={(el) => { if (el) segmentRefs.current.set(s.idx, el); else segmentRefs.current.delete(s.idx); }}
                className={`rounded-xl border p-3 transition-colors ${highlightIdx === s.idx ? 'border-teal-600 bg-teal-50 dark:bg-teal-950/50' : 'border-zinc-200 dark:border-zinc-800'}`}>
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm">
                  <button type="button" onClick={() => seekToMs(s.start_ms, s.idx)}
                    aria-label={`Lompat ke ${formatMs(s.start_ms)}`}
                    className="font-mono text-xs font-medium text-teal-800 underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-teal-600 dark:text-teal-200">
                    [{formatMs(s.start_ms)}]
                  </button>
                  <span className="text-xs font-medium text-zinc-500">{s.speaker || 'Pembicara'}</span>
                  {s.edited ? <Badge>sudah diedit</Badge> : null}
                  <button type="button"
                    className="no-print ml-auto text-xs text-zinc-500 underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-teal-600"
                    onClick={() => { setEditingIdx(s.idx); setEditText(s.text); }}>
                    Edit
                  </button>
                </div>
                {editingIdx === s.idx ? (
                  <form className="mt-2 space-y-2"
                    onSubmit={(e) => { e.preventDefault(); if (editText.trim()) editMut.mutate({ idx: s.idx, text: editText.trim() }); }}>
                    <label htmlFor={`edit-${s.idx}`} className="sr-only">Teks segmen {formatMs(s.start_ms)}</label>
                    <textarea id={`edit-${s.idx}`} rows={3} className={inputCls} value={editText} autoFocus
                      onChange={(e) => setEditText(e.target.value)} />
                    <div className="flex gap-2">
                      <button type="submit" className={btnPrimary} disabled={editMut.isPending}>
                        {editMut.isPending ? 'Menyimpan…' : 'Simpan koreksi'}
                      </button>
                      <button type="button" className={btnSecondary} onClick={() => setEditingIdx(null)}>Batal</button>
                    </div>
                  </form>
                ) : (
                  <button type="button" onClick={() => seekToMs(s.start_ms, s.idx)}
                    className="mt-1 block w-full text-left leading-relaxed focus-visible:outline-2 focus-visible:outline-teal-600">
                    {s.text}
                  </button>
                )}
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      {tab === 'tanya' ? (
        <section role="tabpanel" aria-label="Tanya" className={cardCls}>
          <AskBox
            endpoint={`/meetings/${id}/ask`}
            mode="post"
            useKbDefault={m.use_kb !== false}
            disabled={!done}
            disabledHint={!done ? 'Tanya tersedia setelah rapat selesai diproses.' : undefined}
            onCitation={onCitation}
          />
        </section>
      ) : null}

      {tab === 'aksi' ? (
        <section role="tabpanel" aria-label="Aksi" className={cardCls}>
          {!done ? <Spinner label="Action items dibuat bersama ringkasan…" /> : null}
          {done && summary.isPending ? <Skeleton rows={3} /> : null}
          {done && summary.isError && !(summary.error instanceof ApiError && summary.error.status === 404) ? (
            <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
          ) : null}
          {done && !summary.isPending && actionItems.length === 0 ? (
            <EmptyState>Tidak ada action item yang terdeteksi di rapat ini.</EmptyState>
          ) : null}
          <ul className="space-y-3">
            {actionItems.map((a, i) => {
              const isChecked = checked[i] ?? !!a.done;
              return (
                <li key={i} className="flex items-start gap-3 rounded-xl border border-zinc-200 p-3 dark:border-zinc-800">
                  <input id={`action-${i}`} type="checkbox" checked={isChecked}
                    onChange={(e) => toggleAction(i, e.target.checked)}
                    className="mt-1 h-4 w-4 shrink-0 accent-teal-700" />
                  <div className="text-sm">
                    <label htmlFor={`action-${i}`} className={isChecked ? 'text-zinc-500 line-through' : ''}>
                      {a.task}
                    </label>
                    <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-zinc-500">
                      {a.owner ? <span>Penanggung jawab: {a.owner}</span> : null}
                      {a.due ? <span>Tenggat: {a.due}</span> : null}
                      {a.ref_start_ms != null ? (
                        <button type="button" className="text-teal-800 underline-offset-2 hover:underline dark:text-teal-200"
                          onClick={() => { setTab('transkrip'); setTimeout(() => seekToMs(a.ref_start_ms as number), 50); }}>
                          [{formatMs(a.ref_start_ms)}]
                        </button>
                      ) : null}
                    </p>
                  </div>
                </li>
              );
            })}
          </ul>
          {actionItems.length ? (
            <p className="mt-4 text-xs text-zinc-500">
              Centang tersimpan di browser ini untuk rapat ini.
            </p>
          ) : null}
        </section>
      ) : null}

      <ConfirmDialog
        open={confirmDelete}
        title="Hapus rapat ini?"
        body="Ini menghapus audio, transkrip, dan indeks secara permanen."
        confirmLabel="Hapus permanen"
        danger
        busy={deleteMut.isPending}
        onCancel={() => setConfirmDelete(false)}
        onConfirm={() => deleteMut.mutate()}
      />
    </div>
  );
}

export default function MeetingDetailPage() {
  return (
    <React.Suspense fallback={<Skeleton rows={5} />}>
      <MeetingDetailInner />
    </React.Suspense>
  );
}
