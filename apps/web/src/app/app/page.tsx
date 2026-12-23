'use client';
import { Friend } from '@/components/Cast';

import React from 'react';

import { Mic, FileAudio, Upload, Search, Trash2, ArrowUpRight, AudioLines } from 'lucide-react';
import Link from 'next/link';
import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatDate, formatDuration, statusLabel } from '@/lib/format';
import type { Meeting, Usage } from '@/lib/types';
import QuotaBanner from '@/components/QuotaBanner';
import {
  Alert,
  Badge,
  btnSecondary,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  inputCls,
  Skeleton,
} from '@/components/ui';
import { InstallPrompt } from '@/components/pwa';

export default function DashboardPage() {
  const qc = useQueryClient();
  const [search, setSearch] = React.useState('');
  const [statusFilter, setStatusFilter] = React.useState('all');
  const [modeFilter, setModeFilter] = React.useState('all');
  const [toDelete, setToDelete] = React.useState<Meeting | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);

  const [term, setTerm] = React.useState('');
  React.useEffect(() => {
    const timer = setTimeout(() => setTerm(search.trim()), 180);
    return () => clearTimeout(timer);
  }, [search]);
  const meetings = useInfiniteQuery({
    queryKey: ['meetings', term, statusFilter, modeFilter],
    placeholderData: keepPreviousData,
    queryFn: ({ pageParam }) =>
      apiFetch<{ items: Meeting[]; next_cursor: string | null }>(
        `/meetings?limit=20&q=${encodeURIComponent(term)}&status=${statusFilter}&mode=${modeFilter}${pageParam ? `&cursor=${encodeURIComponent(pageParam)}` : ''}`,
      ),
    initialPageParam: '' as string,
    getNextPageParam: (last) => last.next_cursor || undefined,
    refetchInterval: (q) => {
      const items = q.state.data?.pages.flatMap((p) => p.items) || [];
      return items.some((m) => !['done', 'failed'].includes(m.status)) ? 3000 : false;
    },
  });
  const usage = useQuery({ queryKey: ['usage'], queryFn: () => apiFetch<Usage>('/usage') });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/meetings/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      setToDelete(null);
      qc.invalidateQueries({ queryKey: ['meetings'] });
      qc.invalidateQueries({ queryKey: ['usage'] });
    },
    onError: (err) => setActionError(messageForError(err)),
  });

  const all = meetings.data?.pages.flatMap((p) => p.items) || [];
  const filtered = all.filter((m) => {
    if (search && !m.title.toLowerCase().includes(search.trim().toLowerCase())) return false;
    if (statusFilter === 'done' && m.status !== 'done') return false;
    if (statusFilter === 'failed' && m.status !== 'failed') return false;
    if (statusFilter === 'processing' && ['done', 'failed'].includes(m.status)) return false;
    const mode = m.mode || 'cloud';
    if (modeFilter !== 'all' && mode !== modeFilter) return false;
    return true;
  });

  const filtering = !!search.trim() || statusFilter !== 'all' || modeFilter !== 'all';
  const latest = all.find((m) => m.status === 'done');
  return (
    <div className="stack room">
      <header className="welcome">
        <div>
          <h1>Rapat saya</h1>
          <p>Mulai rekaman baru atau lanjutkan dari catatan sebelumnya.</p>
          <div className="row">
            <Link className="button primary" href="/app/live">
              <Mic />
              Rekam langsung
            </Link>
            <Link className="button secondary" href="/app/new">
              <Upload />
              Unggah
            </Link>
          </div>
        </div>
        {latest ? (
          <Link href={'/app/m/' + latest.id} className="recent-note">
            <Friend index={3} size={85} />
            <span>
              <small>Catatan terakhir</small>
              <strong>{latest.title || 'Rapat tanpa judul'}</strong>
              <small>{formatDuration(latest.duration_sec)}</small>
            </span>
            <ArrowUpRight size={20} />
          </Link>
        ) : (
          <Link className="recent-note starter" href="/app/kb">
            <Friend index={1} size={85} />
            <span>
              <small>Referensi tim</small>
              <strong>Tanya dokumen</strong>
              <small>PDF, DOCX, TXT, atau catatan</small>
            </span>
            <ArrowUpRight size={20} />
          </Link>
        )}
      </header>
      {usage.data && <QuotaBanner usage={usage.data} />}
      <section className="panel library">
        <div className="spread">
          <h2>Riwayat rapat</h2>
          <Link href="/app/private" className="text-action">
            Rekaman privat <ArrowUpRight />
          </Link>
        </div>
        <div className="filters">
          <label className="search">
            <Search />
            <input
              type="search"
              aria-label="Cari rapat"
              maxLength={300}
              className={inputCls}
              placeholder="Cari judul rapat"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <select
            className={inputCls}
            aria-label="Filter status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="all">Semua status</option>
            <option value="processing">Memproses</option>
            <option value="done">Selesai</option>
            <option value="failed">Gagal</option>
          </select>
          <select
            className={inputCls}
            aria-label="Filter mode"
            value={modeFilter}
            onChange={(e) => setModeFilter(e.target.value)}
          >
            <option value="all">Semua mode</option>
            <option value="cloud">Cloud</option>
            <option value="private">Privat</option>
          </select>
        </div>
        {meetings.isPending && <Skeleton />}
        {meetings.isError && <ErrorState error={meetings.error} onRetry={() => meetings.refetch()} />}
        {meetings.data && !all.length && !filtering ? (
          <div className="first-use">
            <Friend index={3} size={85} />
            <h2>Belum ada catatan rapat</h2>
            <p>Transkrip dan ringkasan rapat pertamamu akan muncul di sini.</p>
            <Link className="text-action" href="/app/live">
              Mulai merekam
              <ArrowUpRight />
            </Link>
          </div>
        ) : meetings.data && !filtered.length ? (
          <EmptyState>
            <p>
              {meetings.isFetching || term !== search.trim()
                ? 'Mencari rapat…'
                : 'Tidak ada rapat yang cocok.'}
            </p>
            <button
              className="text-action"
              onClick={() => {
                setSearch('');
                setModeFilter('all');
                setStatusFilter('all');
              }}
            >
              Atur ulang filter
            </button>
          </EmptyState>
        ) : null}
        <ul className="records">
          {filtered.map((m) => (
            <li key={m.id}>
              <Link href={'/app/m/' + m.id}>
                <span className="record-symbol" data-kind={m.source}>
                  {m.source === 'live' ? <AudioLines /> : <FileAudio />}
                </span>
                <span>
                  <strong>{m.title || 'Rapat tanpa judul'}</strong>
                  <small>
                    {formatDate(m.created_at)} · {formatDuration(m.duration_sec)} ·{' '}
                    {m.mode === 'private' ? 'Privat' : 'Cloud'}
                  </small>
                  {m.status === 'failed' && m.error_code && <small>{m.error_code}</small>}
                </span>
                <Badge tone={m.status === 'done' ? 'teal' : m.status === 'failed' ? 'red' : 'amber'}>
                  {statusLabel(m.status)}
                </Badge>
              </Link>
              <button
                className="icon-button remove"
                aria-label={'Hapus rapat ' + m.title}
                onClick={() => {
                  setActionError(null);
                  setToDelete(m);
                }}
              >
                <Trash2 />
              </button>
            </li>
          ))}
        </ul>
        {meetings.hasNextPage && (
          <button
            className={btnSecondary + ' mt-4'}
            disabled={meetings.isFetchingNextPage}
            onClick={() => meetings.fetchNextPage()}
          >
            {meetings.isFetchingNextPage ? 'Memuat…' : 'Muat lebih banyak'}
          </button>
        )}
      </section>
      <InstallPrompt />
      <ConfirmDialog
        open={!!toDelete}
        title="Hapus rapat ini?"
        body={
          <>
            <p>Rekaman “{toDelete?.title}”, transkrip, dan indeksnya akan dihapus permanen.</p>
            {actionError && <Alert kind="error">{actionError}</Alert>}
          </>
        }
        confirmLabel="Hapus permanen"
        danger
        busy={deleteMut.isPending}
        onCancel={() => setToDelete(null)}
        onConfirm={() => toDelete && deleteMut.mutate(toDelete.id)}
      />
    </div>
  );
}
