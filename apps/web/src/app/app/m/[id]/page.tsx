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
import { SegmentLanguage, MeetingSurface, Utterance } from '@/components/MeetingSurface';
import CorrectionReview from '@/components/CorrectionReview';
import AskBox from '@/components/AskBox';
import { useDeviceAI } from '@/components/DeviceAI';
import { accountAiRequest, useTextConnection } from '@/lib/account-ai';
import { FileText, AudioLines, MessageCircle, ListChecks } from 'lucide-react';
import {
  Alert,
  Badge,
  btnPrimary,
  btnSecondary,
  cardCls,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  inputCls,
  Skeleton,
  Spinner,
} from '@/components/ui';

const TABS = [
  { id: 'ringkasan', label: 'Ringkasan' },
  { id: 'transkrip', label: 'Transkrip' },
  { id: 'tanya', label: 'Tanya' },
  { id: 'aksi', label: 'Aksi' },
] as const;
type TabId = (typeof TABS)[number]['id'];

function MeetingDetailInner() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const router = useRouter();
  const searchParams = useSearchParams();
  const qc = useQueryClient();
  const { account } = useDeviceAI();
  const { cloud: ai, selection: connection } = useTextConnection(account);
  const initialTab = (
    TABS.some((t) => t.id === searchParams.get('tab')) ? searchParams.get('tab') : 'ringkasan'
  ) as TabId;
  const [search, find] = React.useState('');
  const [tab, setTab] = React.useState<TabId>(initialTab);
  const [highlightIdx, setHighlightIdx] = React.useState<number | null>(null);
  const [editingIdx, setEditingIdx] = React.useState<number | null>(null);
  const [editText, setEditText] = React.useState('');
  const [titleDraft, setTitleDraft] = React.useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = React.useState(false);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const audioRef = React.useRef<HTMLAudioElement>(null);
  const segmentRefs = React.useRef<Map<number, HTMLElement>>(new Map());

  const meeting = useQuery({
    queryKey: ['meeting', id],
    queryFn: () => apiFetch<Meeting>(`/meetings/${id}`, {
      signal: AbortSignal.timeout(12000),
    }),
    retry: (count, err) => !(err instanceof ApiError && [401, 403, 404].includes(err.status))
      && count < 1,
    refetchInterval: (q) => {
      const m = q.state.data;
      return m && !['done', 'failed'].includes(m.status) ? 3000 : false;
    },
  });
  const done = meeting.data?.status === 'done';
  const transcript = useQuery({
    // A late processing response must never replace the final transcript.
    queryKey: ['transcript', id, done],
    queryFn: () => apiFetch<{ segments: Segment[]; version: number; can_correct: boolean }>(`/meetings/${id}/transcript`),
    enabled: !!meeting.data && meeting.data.status !== 'failed',
    refetchInterval: done ? false : 3000,
  });
  const summary = useQuery({
    queryKey: ['summary', id],
    queryFn: () => apiFetch<Summary & { version: number }>(`/meetings/${id}/summary`),
    enabled: !!done,
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 2,
  });

  const generate = useMutation({
    mutationFn: async () => apiFetch<Summary & { version: number }>(`/meetings/${id}/summary`, {
      method: 'POST', ...await accountAiRequest(account, ai.data?.connection),
    }),
    onSuccess: (data) => { qc.setQueryData(['summary', id], data); },
  });
  const attempted = React.useRef<string | null>(null);
  const missingSummary = summary.error instanceof ApiError && summary.error.status === 404;
  const extractiveSummary = summary.data?.model === 'extractive-fallback';
  React.useEffect(() => {
    if (!done || !connection || !(missingSummary || extractiveSummary) || !account || attempted.current === id
      || meeting.data?.error_code === 'account_llm_unavailable') return;
    attempted.current = id;
    generate.mutate();
  }, [account, connection, done, generate, id, meeting.data?.error_code, missingSummary, extractiveSummary]);
  const segments = transcript.data?.segments || [];
  const actionItems = summary.data?.action_items || [];

  const taskMut = useMutation({
    mutationFn: ({ index, value }: { index: number; value: boolean }) =>
      apiFetch(`/meetings/${id}/tasks/${index}`, { method: 'PATCH', body: { done: value } }),
    onMutate: async ({ index, value }) => {
      setActionError(null);
      await qc.cancelQueries({ queryKey: ['summary', id] });
      const last = qc.getQueryData<Summary>(['summary', id]);
      if (last)
        qc.setQueryData(['summary', id], {
          ...last,
          action_items: last.action_items.map((item, i) => (i === index ? { ...item, done: value } : item)),
        });
      return last;
    },
    onError: (error, _, last) => {
      if (last) qc.setQueryData(['summary', id], last);
      setActionError(messageForError(error));
    },
  });

  const [speaker, setSpeaker] = React.useState('');
  const [newName, setNewName] = React.useState('');
  const speakers = Array.from(new Set(segments.map((s) => s.speaker).filter(Boolean)));
  const speakerMut = useMutation({
    mutationFn: () => apiFetch(`/meetings/${id}/speaker`, {
      method: 'PATCH', body: { previous: speaker, name: newName.trim() },
    }),
    onSuccess: async () => {
      setActionError(null);
      setSpeaker('');
      setNewName('');
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['transcript', id] }),
        qc.invalidateQueries({ queryKey: ['summary', id] }),
      ]);
    },
    onError: (err) => setActionError(messageForError(err)),
  });

  const renameMut = useMutation({
    mutationFn: (title: string) => apiFetch(`/meetings/${id}`, { method: 'PATCH', body: { title } }),
    onSuccess: () => {
      setTitleDraft(null);
      qc.invalidateQueries({ queryKey: ['meeting', id] });
      qc.invalidateQueries({ queryKey: ['meetings'] });
    },
    onError: (err) => setActionError(messageForError(err)),
  });
  const deleteMut = useMutation({
    mutationFn: () => apiFetch(`/meetings/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['meetings'] });
      router.replace('/app');
    },
    onError: (err) => setActionError(messageForError(err)),
  });
  const editMut = useMutation({
    mutationFn: ({ idx, text }: { idx: number; text: string }) =>
      apiFetch(`/meetings/${id}/segments/${idx}`, { method: 'PATCH', body: { text } }),
    onSuccess: () => {
      setEditingIdx(null);
      qc.invalidateQueries({ queryKey: ['transcript', id] });
      qc.invalidateQueries({ queryKey: ['summary', id] });
      qc.invalidateQueries({ queryKey: ['corrections', id] });
    },
    onError: (err) => setActionError(messageForError(err)),
  });

  function seekToMs(ms: number, segIdx?: number) {
    find('');
    const idx =
      segIdx ??
      segments.find((s) => ms === s.start_ms)?.idx ??
      segments.find((s) => ms >= s.start_ms && ms < s.end_ms)?.idx ??
      segments.reduce<number | null>(
        (best, s) =>
          best === null ||
          Math.abs(s.start_ms - ms) < Math.abs((segments.find((x) => x.idx === best)?.start_ms ?? 0) - ms)
            ? s.idx
            : best,
        null,
      );
    if (idx != null) {
      setHighlightIdx(idx);
      requestAnimationFrame(() => {
        segmentRefs.current.get(idx)?.scrollIntoView({ block: 'center' });
      });
    }
    const audio = audioRef.current;
    if (audio && meeting.data?.audio_url) {
      audio.currentTime = ms / 1000;
      audio.play().catch(() => {
        /* pengguna bisa menekan play sendiri */
      });
    }
  }

  function onCitation(c: Citation) {
    if (c.type === 'document' || c.filename) {
      setNotice(
        `Sumber dari dokumen: ${c.filename || 'dokumen'}${c.page ? `, halaman ${c.page}` : ''}. Buka di Knowledge base untuk melihatnya.`,
      );
      return;
    }
    if (c.start_ms != null) {
      setTab('transkrip');
      setTimeout(() => seekToMs(c.start_ms as number), 50);
      if (!meeting.data?.audio_url) {
        setNotice('Audio tidak tersedia. Kalimat sumber disorot di transkrip.');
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

  async function exportFile(kind: 'txt' | 'md' | 'pdf' | 'json') {
    if (!done || !segments.length) return;
    const title = meeting.data?.title || 'Rapat';
    const filename = (title.replace(/[^\w\- ]+/g, '').trim() || 'rapat') + '.' + kind;
    const overview = summary.data?.summary_md || '';
    const actions = actionItems.map((a) =>
      '- ' + [a.task, a.owner, a.due].filter(Boolean).join(' · ')).join('\n');
    if (kind === 'json') {
      const data = { meeting: meeting.data, summary: summary.data ?? null, segments };
      downloadBlob(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }), filename);
      return;
    }
    const sections = [title, overview && 'Ringkasan\n' + overview,
      actions && 'Tindak lanjut\n' + actions, 'Transkrip\n' + transcriptText()].filter(Boolean);
    if (kind === 'pdf') {
      try {
        const { jsPDF } = await import('jspdf');
        const doc = new jsPDF();
        doc.setProperties({ title });
        doc.setFontSize(11);
        let y = 18;
        for (const section of sections) {
          for (const line of doc.splitTextToSize(section, 174) as string[]) {
            if (y > 279) { doc.addPage(); y = 18; }
            doc.text(line, 18, y);
            y += 5;
          }
          y += 5;
        }
        downloadBlob(doc.output('blob'), filename);
      } catch {
        setActionError('PDF gagal dibuat. Coba lagi atau unduh dalam format lain.');
      }
      return;
    }
    const body = (kind === 'md' ? '# ' : '') + sections.join('\n\n') + '\n';
    downloadBlob(new Blob([body], { type: 'text/plain;charset=utf-8' }), filename);
  }

  if (meeting.isPending) return <Skeleton rows={5} />;
  if (meeting.error instanceof ApiError && meeting.error.status === 404) return (
    <EmptyState>Rapat tidak ditemukan atau sudah dihapus.</EmptyState>
  );
  if (meeting.isError) return <ErrorState error={meeting.error} onRetry={() => meeting.refetch()} />;
  const m = meeting.data;

  return (
    <div className="stack room narrow meeting-detail">
      <header className="stack">
        <div className="spread">
          <Link className="text-action" href="/app">
            Kembali ke rapat
          </Link>
          <div className="row no-print">
            {titleDraft === null && (
              <button type="button" className={btnSecondary} onClick={() => setTitleDraft(m.title)}>
                Ubah judul
              </button>
            )}
            <button
              type="button"
              className="button secondary !text-[var(--error)]"
              onClick={() => setConfirmDelete(true)}
            >
              Hapus rapat
            </button>
          </div>
        </div>
        {titleDraft !== null ? (
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault();
              if (titleDraft.trim()) renameMut.mutate(titleDraft.trim());
            }}
          >
            <label htmlFor="rename" className="sr-only">
              Judul rapat
            </label>
            <input
              id="rename"
              className={inputCls}
              value={titleDraft}
              autoFocus
              maxLength={200}
              onChange={(e) => setTitleDraft(e.target.value)}
            />
            <button type="submit" className={btnPrimary} disabled={renameMut.isPending}>
              Simpan
            </button>
            <button type="button" className={btnSecondary} onClick={() => setTitleDraft(null)}>
              Batal
            </button>
          </form>
        ) : (
          <h1 className="text-2xl font-semibold">{m.title || 'Rapat tanpa judul'}</h1>
        )}
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-zinc-500">
          <span>
            {formatDate(m.created_at)} · {formatDuration(m.duration_sec)} ·{' '}
            {m.source === 'live' ? 'Rekam langsung' : 'Unggahan'}
          </span>
          <Badge tone={(m.mode || 'cloud') === 'private' ? 'amber' : 'teal'}>
            {(m.mode || 'cloud') === 'private' ? 'Privat' : 'Cloud'}
          </Badge>
          <Badge tone={m.status === 'done' ? 'teal' : m.status === 'failed' ? 'red' : 'amber'}>
            {statusLabel(m.status)}
          </Badge>
        </p>
      </header>

      {notice ? <Alert kind="info">{notice}</Alert> : null}
      {actionError ? <Alert kind="error">{actionError}</Alert> : null}

      {m.status !== 'done' && m.status !== 'failed' ? (
        <Alert kind="info">
          <span className="flex items-center gap-2">
            <span
              aria-hidden
              className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-300 border-t-teal-700"
            />
            {m.stage === 'summarizing'
              ? 'Membuat ringkasan…'
              : m.status === 'queued'
                ? 'Mengantre untuk ditranskripsi…'
                : 'Mentranskripsi…'}{' '}
            Halaman ini memperbarui diri tiap 3 detik.
          </span>
        </Alert>
      ) : null}
      {m.status === 'failed' ? (
        <Alert kind="error">
          Gagal memproses file ini. Coba lagi atau hubungi kami (kode: {m.error_code || 'internal_error'}
          ).{' '}
          <Link href="/app/new" className="font-medium underline underline-offset-2">
            Unggah ulang
          </Link>
        </Alert>
      ) : null}

      {m.audio_url ? (
        <div className={`${cardCls} no-print !p-4`}>
          <label htmlFor="audio-player" className="mb-2 block text-sm font-medium">
            Audio rapat
          </label>
          <audio
            id="audio-player"
            ref={audioRef}
            controls
            src={m.audio_url}
            className="w-full"
            preload="metadata"
          />
          <p className="mt-1 text-xs text-zinc-500">
            Klik segmen transkrip atau sitasi untuk lompat ke bagian audio itu.
          </p>
        </div>
      ) : done ? (
        <p className="hint no-print">Audio tidak disimpan. Transkrip dan catatan tetap tersedia.</p>
      ) : null}
      {m.status !== 'failed' && (
        <>
          <div role="tablist" aria-label="Detail rapat" className="segments no-print">
            {TABS.map((t, i) => (
              <button
                id={'tab-' + t.id}
                key={t.id}
                role="tab"
                aria-controls={tab === t.id ? t.id : undefined}
                aria-selected={tab === t.id}
                tabIndex={tab === t.id ? 0 : -1}
                onClick={() => setTab(t.id)}
                onKeyDown={(e) => {
                  const target = (
                    { ArrowRight: (i + 1) % 4, ArrowLeft: (i + 3) % 4, Home: 0, End: 3 } as Record<
                      string,
                      number
                    >
                  )[e.key];
                  if (target == null) return;
                  e.preventDefault();
                  const next = TABS[target].id;
                  setTab(next);
                  document.getElementById('tab-' + next)?.focus();
                }}
              >
                {React.createElement([FileText, AudioLines, MessageCircle, ListChecks][i])}
                {t.label}
                {t.id === 'aksi' && actionItems.length ? ' (' + actionItems.length + ')' : ''}
              </button>
            ))}
          </div>
          {done && transcript.data?.version != null && (
            <p className="my-2 text-sm">
              {tab === 'ringkasan' || tab === 'aksi' ? 'Ringkasan dan aksi' : tab === 'tanya' ? 'Tanya jawab' : 'Transkrip'}
              {' · '}
              {((tab === 'ringkasan' || tab === 'aksi') ? summary.data?.version : transcript.data.version)
                ? 'Versi terkoreksi ' + ((tab === 'ringkasan' || tab === 'aksi') ? summary.data?.version : transcript.data.version)
                : 'Versi asli'}
            </p>
          )}
          {done && (tab === 'ringkasan' || tab === 'aksi') && summary.data && transcript.data &&
            summary.data.version < transcript.data.version && (
              <Alert>Ringkasan dan tugas berasal dari transkrip asli. Koreksi tersimpan di transkrip dan tersedia untuk tanya jawab. Buat ringkasan ulang untuk menyertakan koreksi.</Alert>
            )}
          {done && tab === 'transkrip' && transcript.data?.can_correct && <CorrectionReview id={id} />}
          {tab === 'ringkasan' ? (
            <section id="ringkasan" role="tabpanel" aria-label="Ringkasan" className={cardCls}>
              {!done ? <Spinner label="Ringkasan dibuat setelah transkrip selesai…" /> : null}
              {done && summary.isPending ? <Skeleton rows={4} /> : null}
              {done && (generate.isPending || generate.error) && (
                generate.isPending ? <Spinner label="Meminta ringkasan dari model bahasa…" /> :
                  <Alert kind="error">{messageForError(generate.error)}</Alert>
              )}
              {done && summary.data?.model === 'extractive-fallback' && (
                <p className="hint">Ringkasan berupa kutipan transkrip. Rekaman ini belum diringkas oleh model bahasa.</p>
              )}
              {done && connection && !generate.isPending && (
                <button type="button" className={btnSecondary} onClick={() => generate.mutate()}>
                  {summary.data ? 'Buat ringkasan ulang' : 'Buat ringkasan dan tugas'}
                </button>
              )}
              {done && summary.isError && !generate.isPending ? (
                summary.error instanceof ApiError && summary.error.status === 404 ? (
                  <EmptyState>{meeting.data?.error_code === 'account_llm_unavailable'
                    ? 'Penyedia tidak bisa membuat ringkasan. Periksa koneksi AI lalu coba lagi.'
                    : 'Ringkasan belum tersedia untuk rapat ini.'}</EmptyState>
                ) : (
                  <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
                )
              ) : null}
              {summary.data ? (
                summary.data.summary_md.trim() ? (
                  <Markdown
                    text={summary.data.summary_md}
                    onCitation={(ref) => {
                      const c: Citation = { ref, type: 'transcript' };
                      const match = ref.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
                      if (match) {
                        c.start_ms = match[3]
                          ? ((Number(match[1]) * 60 + Number(match[2])) * 60 + Number(match[3])) * 1000
                          : (Number(match[1]) * 60 + Number(match[2])) * 1000;
                        onCitation(c);
                      }
                    }}
                  />
                ) : (
                  <EmptyState>Rapat terlalu singkat untuk diringkas.</EmptyState>
                )
              ) : null}
              <p className="mt-5 text-xs text-zinc-500">
                Ringkasan dibuat AI dan bisa keliru. Periksa transkrip asli untuk hal penting.
              </p>
            </section>
          ) : null}

          {tab === 'transkrip' ? (
            <section id="transkrip" role="tabpanel" aria-label="Transkrip" className="stack panel">
              <input
                type="search"
                className={inputCls}
                aria-label="Cari di transkrip"
                value={search}
                onChange={(e) => find(e.target.value)}
                placeholder="Cari kalimat atau nama pembicara"
              />
              {search && (
                <p className="hint" role="status">
                  {
                    segments.filter((s) =>
                      ((s.speaker || '') + ' ' + s.text).toLowerCase().includes(search.toLowerCase()),
                    ).length
                  }{' '}
                  segmen ditemukan
                </p>
              )}
              <div className="no-print flex flex-wrap gap-2">
                <button
                  type="button"
                  className={btnSecondary}
                  onClick={copyTranscript}
                  disabled={!segments.length}
                >
                  Salin
                </button>
                <span className="row text-sm">
                  <span className="text-zinc-500">Ekspor:</span>
                  <button
                    type="button"
                    className={btnSecondary}
                    onClick={() => exportFile('txt')}
                    disabled={!done || !segments.length}
                  >
                    TXT
                  </button>
                  <button
                    type="button"
                    className={btnSecondary}
                    onClick={() => exportFile('md')}
                    disabled={!done || !segments.length}
                  >
                    MD
                  </button>
                  <button
                    type="button"
                    className={btnSecondary}
                    onClick={() => exportFile('pdf')}
                    disabled={!done || !segments.length}
                  >
                    PDF
                  </button>
                  <button type="button" className={btnSecondary}
                    onClick={() => void exportFile('json')} disabled={!done || !segments.length}>
                    JSON
                  </button>
                </span>
              </div>
              {done && speakers.length > 0 && (
                <details className="mb-3">
                  <summary className="cursor-pointer">Ubah nama pembicara</summary>
                  <p className="hint">
                    Periksa label otomatis. Perubahan berlaku untuk semua ucapan dengan label ini
                    dan pemilik tugas yang cocok di rapat ini.
                  </p>
                  <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
                    e.preventDefault();
                    if (speaker && newName.trim() && !speakerMut.isPending) speakerMut.mutate();
                  }}>
                    <label>Pembicara saat ini
                      <select className={inputCls} value={speaker} required
                        onChange={(e) => setSpeaker(e.target.value)}>
                        <option value="">Pilih pembicara</option>
                        {speakers.map((name) => name && <option key={name}>{name}</option>)}
                      </select>
                    </label>
                    <label>Nama baru
                      <input className={inputCls} value={newName} required maxLength={60}
                        onChange={(e) => setNewName(e.target.value)} />
                    </label>
                    <button className={btnSecondary} type="submit"
                      disabled={!speaker || !newName.trim() || speakerMut.isPending}>
                      Simpan nama
                    </button>
                  </form>
                </details>
              )}
              {segments.length > 0 && !speakers.length && (
                <p className="hint">Pemisahan pembicara otomatis belum tersedia pada transkrip ini.</p>
              )}
              {transcript.isPending ? <Skeleton rows={5} /> : null}
              {transcript.isError ? (
                <ErrorState error={transcript.error} onRetry={() => transcript.refetch()} />
              ) : null}
              {transcript.data && segments.length === 0 ? (
                <EmptyState>
                  {done
                    ? 'Transkrip kosong. Mungkin rekamannya tidak berisi suara yang jelas.'
                    : 'Transkrip sedang dibuat…'}
                </EmptyState>
              ) : null}
              {search &&
                !segments.some((s) =>
                  ((s.speaker || '') + ' ' + s.text).toLowerCase().includes(search.toLowerCase()),
                ) && (
                  <p role="status" className="muted">
                    Tidak ada bagian yang cocok.
                  </p>
                )}
              <ol className="space-y-2">
                {segments
                  .filter((s) =>
                    ((s.speaker || '') + ' ' + s.text).toLowerCase().includes(search.toLowerCase()),
                  )
                  .map((s) => (
                    <li
                      key={s.idx}
                      ref={(el) => {
                        if (el) segmentRefs.current.set(s.idx, el);
                        else segmentRefs.current.delete(s.idx);
                      }}
                      className={`rounded-xl border p-3 transition-colors ${highlightIdx === s.idx ? 'border-teal-600 bg-teal-50 dark:bg-teal-950/50' : 'border-zinc-200 dark:border-zinc-800'}`}
                    >
                      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm">
                        <button
                          type="button"
                          onClick={() => seekToMs(s.start_ms, s.idx)}
                          aria-label={`Lompat ke ${formatMs(s.start_ms)}`}
                          className="font-mono text-xs font-medium text-teal-800 underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-teal-600 dark:text-teal-200"
                        >
                          [{formatMs(s.start_ms)}]
                        </button>
                        <span className="text-xs font-medium text-zinc-500">{s.speaker || 'Belum teridentifikasi'}</span>
                        <SegmentLanguage language={s.language} />
                        {s.edited ? <Badge>sudah diedit</Badge> : null}
                        <button
                          type="button"
                          className="no-print ml-auto text-xs text-zinc-500 underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-teal-600"
                          onClick={() => {
                            setEditingIdx(s.idx);
                            setEditText(s.text);
                          }}
                        >
                          Edit
                        </button>
                      </div>
                      {editingIdx === s.idx ? (
                        <form
                          className="mt-2 space-y-2"
                          onSubmit={(e) => {
                            e.preventDefault();
                            if (editText.trim()) editMut.mutate({ idx: s.idx, text: editText.trim() });
                          }}
                        >
                          <label htmlFor={`edit-${s.idx}`} className="sr-only">
                            Teks segmen {formatMs(s.start_ms)}
                          </label>
                          <textarea
                            id={`edit-${s.idx}`}
                            rows={3}
                            className={inputCls}
                            value={editText}
                            autoFocus
                            onChange={(e) => setEditText(e.target.value)}
                          />
                          <div className="flex gap-2">
                            <button type="submit" className={btnPrimary} disabled={editMut.isPending}>
                              {editMut.isPending ? 'Menyimpan…' : 'Simpan koreksi'}
                            </button>
                            <button
                              type="button"
                              className={btnSecondary}
                              onClick={() => setEditingIdx(null)}
                            >
                              Batal
                            </button>
                          </div>
                        </form>
                      ) : (
                        <button
                          type="button"
                          onClick={() => seekToMs(s.start_ms, s.idx)}
                          className="mt-1 block w-full text-left leading-relaxed focus-visible:outline-2 focus-visible:outline-teal-600"
                        >
                          {s.text}
                        </button>
                      )}
                    </li>
                  ))}
              </ol>
            </section>
          ) : null}
          <section
            id="tanya"
            hidden={tab !== 'tanya'}
            role="tabpanel"
            aria-label="Tanya"
            className="review-ask"
          >
            <MeetingSurface className="meeting-surface">
              <section className="conversation">
                <h2>Transkrip</h2>
                <div className="transcript" tabIndex={0} role="region" aria-label="Baca transkrip rapat">
                  {segments.map((s, i) => (
                    <Utterance key={s.idx} index={i} speaker={s.speaker} language={s.language} time={formatMs(s.start_ms)}>
                      <button
                        type="button"
                        className="text-left"
                        onClick={() => {
                          setTab('transkrip');
                          seekToMs(s.start_ms, s.idx);
                        }}
                      >
                        {s.text}
                      </button>
                    </Utterance>
                  ))}
                  {transcript.isError ? (
                    <ErrorState error={transcript.error} onRetry={() => transcript.refetch()} />
                  ) : !segments.length && (
                    <p className="hint">{transcript.isPending ? 'Memuat transkrip…' :
                      done ? 'Belum ada transkrip.' : 'Transkrip sedang dibuat…'}</p>
                  )}
                </div>
                <div className="source-line">
                  <span>{m.source === 'live' ? 'Rekam langsung' : 'Unggahan'}</span>
                  <span>{formatDuration(m.duration_sec)}</span>
                </div>
              </section>
              <section className="dialogue">
                <h2>Tanya Recaps</h2>
                <AskBox key={transcript.data?.version}
                  endpoint={`/meetings/${id}/ask`}
                  mode="post"
                  useKbDefault={m.use_kb !== false}
                  showKbToggle={m.use_kb !== false}
                  disabled={!done}
                  disabledHint={!done ? 'Tanya tersedia setelah rapat selesai diproses.' : undefined}
                  onCitation={onCitation}
                />
              </section>
            </MeetingSurface>
          </section>
          {tab === 'aksi' ? (
            <section id="aksi" role="tabpanel" aria-label="Aksi" className={cardCls}>
              {!done ? <Spinner label="Daftar tugas dibuat bersama ringkasan…" /> : null}
              {done && summary.isPending ? <Skeleton rows={3} /> : null}
              {done &&
              summary.isError &&
              !(summary.error instanceof ApiError && summary.error.status === 404) ? (
                <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
              ) : null}
              {done && !summary.isPending && actionItems.length === 0 ? (
                <EmptyState>Tidak ada tugas yang terdeteksi di rapat ini.</EmptyState>
              ) : null}
              <ul className="space-y-3">
                {actionItems.map((a, i) => {
                  const isChecked = !!a.done;
                  return (
                    <li
                      key={i}
                      className="flex items-start gap-3 rounded-xl border border-zinc-200 p-3 dark:border-zinc-800"
                    >
                      <input
                        id={`action-${i}`}
                        type="checkbox"
                        checked={isChecked}
                        disabled={taskMut.isPending}
                        onChange={(e) => taskMut.mutate({ index: i, value: e.target.checked })}
                        className="mt-1 h-4 w-4 shrink-0 accent-teal-700"
                      />
                      <div className="text-sm">
                        <label
                          htmlFor={`action-${i}`}
                          className={isChecked ? 'text-zinc-500 line-through' : ''}
                        >
                          {a.task}
                        </label>
                        <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-zinc-500">
                          {a.owner ? <span>Penanggung jawab: {a.owner}</span> : null}
                          {a.due ? <span>Tenggat: {a.due}</span> : null}
                          {a.ref_start_ms != null ? (
                            <button
                              type="button"
                              className="text-teal-800 underline-offset-2 hover:underline dark:text-teal-200"
                              onClick={() => {
                                setTab('transkrip');
                                setTimeout(() => seekToMs(a.ref_start_ms as number), 50);
                              }}
                            >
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
                  {taskMut.isPending
                    ? 'Menyimpan…'
                    : `${actionItems.filter((a) => a.done).length} dari ${actionItems.length} tugas selesai`}
                </p>
              ) : null}
            </section>
          ) : null}
        </>
      )}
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
