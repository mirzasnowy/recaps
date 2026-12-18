'use client';

import React from 'react';
import Link from 'next/link';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatDate, formatDuration, statusLabel } from '@/lib/format';
import type { Meeting, Usage } from '@/lib/types';
import QuotaBanner from '@/components/QuotaBanner';
import {
  Alert, Badge, btnPrimary, btnSecondary, cardCls, ConfirmDialog, EmptyState, ErrorState,
  inputCls, ProgressBar, Skeleton,
} from '@/components/ui';
import { InstallPrompt } from '@/components/pwa';

export default function DashboardPage() {
  const qc = useQueryClient();
  const [search, setSearch] = React.useState('');
  const [statusFilter, setStatusFilter] = React.useState('all');
  const [modeFilter, setModeFilter] = React.useState('all');
  const [toDelete, setToDelete] = React.useState<Meeting | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);

  const meetings = useInfiniteQuery({
    queryKey: ['meetings'],
    queryFn: ({ pageParam }) =>
      apiFetch<{ items: Meeting[]; next_cursor: string | null }>(
        `/meetings?limit=20${pageParam ? `&cursor=${encodeURIComponent(pageParam)}` : ''}`,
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
    if (search && !m.title.toLowerCase().includes(search.toLowerCase())) return false;
    if (statusFilter === 'done' && m.status !== 'done') return false;
    if (statusFilter === 'failed' && m.status !== 'failed') return false;
    if (statusFilter === 'processing' && ['done', 'failed'].includes(m.status)) return false;
    const mode = m.mode || 'cloud';
    if (modeFilter !== 'all' && mode !== modeFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Rapatmu</h1>
        <div className="flex gap-2">
          <Link href="/app/live" className={btnPrimary}><span aria-hidden className="h-2 w-2 rounded-full bg-white" /> Rekam</Link>
          <Link href="/app/new" className={btnSecondary}>Upload</Link>
        </div>
      </div>

      <InstallPrompt />
      {usage.data ? <QuotaBanner usage={usage.data} /> : null}
      {actionError ? <Alert kind="error">{actionError}</Alert> : null}

      <div className="grid gap-5 lg:grid-cols-3">
        <section className="space-y-4 lg:col-span-2" aria-label="Daftar rapat">
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="flex-1">
              <label htmlFor="search" className="sr-only">Pencarian rapat</label>
              <input id="search" type="search" className={inputCls} placeholder="Cari rapat…"
                value={search} onChange={(e) => setSearch(e.target.value)} />
            </div>
            <div>
              <label htmlFor="filter-status" className="sr-only">Filter status</label>
              <select id="filter-status" className={inputCls} value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="all">Semua status</option>
                <option value="processing">Memproses</option>
                <option value="done">Selesai</option>
                <option value="failed">Gagal</option>
              </select>
            </div>
            <div>
              <label htmlFor="filter-mode" className="sr-only">Filter mode</label>
              <select id="filter-mode" className={inputCls} value={modeFilter}
                onChange={(e) => setModeFilter(e.target.value)}>
                <option value="all">Semua mode</option>
                <option value="cloud">Cloud</option>
                <option value="private">Privat</option>
              </select>
            </div>
          </div>

          {meetings.isPending ? <Skeleton rows={4} /> : null}
          {meetings.isError ? <ErrorState error={meetings.error} onRetry={() => meetings.refetch()} /> : null}
          {meetings.data && all.length === 0 ? (
            <EmptyState>
              <p>Belum ada rapat. Upload rekaman atau mulai rekam untuk mencoba.</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                <Link href="/app/new" className={btnPrimary}>Upload rekaman</Link>
                <Link href="/app/live" className={btnSecondary}>Rekam langsung</Link>
                <Link href="/app/private" className={btnSecondary}>Coba mode Privat</Link>
              </div>
            </EmptyState>
          ) : null}
          {meetings.data && all.length > 0 && filtered.length === 0 ? (
            <EmptyState>Tidak ada rapat yang cocok dengan pencarian atau filtermu.</EmptyState>
          ) : null}

          <ul className="space-y-3">
            {filtered.map((m) => (
              <li key={m.id} className={`${cardCls} !p-4`}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link href={`/app/m/${m.id}`}
                      className="font-medium hover:text-teal-800 hover:underline dark:hover:text-teal-200">
                      {m.title || 'Rapat tanpa judul'}
                    </Link>
                    <p className="mt-1 text-sm text-zinc-500">
                      {formatDate(m.created_at)} · {formatDuration(m.duration_sec)} ·{' '}
                      {m.source === 'live' ? 'Rekam langsung' : 'Upload'}
                    </p>
                    {m.status === 'failed' && m.error_code ? (
                      <p className="mt-1 text-sm text-red-700 dark:text-red-300">
                        Gagal memproses file ini. Coba lagi atau hubungi kami (kode: {m.error_code})
                      </p>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={(m.mode || 'cloud') === 'private' ? 'amber' : 'teal'}>
                      {(m.mode || 'cloud') === 'private' ? 'Privat' : 'Cloud'}
                    </Badge>
                    <Badge tone={m.status === 'done' ? 'teal' : m.status === 'failed' ? 'red' : 'amber'}>
                      {statusLabel(m.status)}
                    </Badge>
                    <button type="button" onClick={() => setToDelete(m)}
                      aria-label={`Hapus rapat ${m.title}`}
                      className="rounded-lg px-2 py-1 text-sm text-red-700 hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-red-600 dark:text-red-300 dark:hover:bg-red-950">
                      Hapus
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>

          {meetings.hasNextPage ? (
            <button type="button" className={btnSecondary}
              disabled={meetings.isFetchingNextPage}
              onClick={() => meetings.fetchNextPage()}>
              {meetings.isFetchingNextPage ? 'Memuat…' : 'Muat lebih banyak'}
            </button>
          ) : null}
        </section>

        <aside className="space-y-5" aria-label="Kuota dan jalan pintas">
          <section className={cardCls} aria-label="Kartu kuota">
            <h2 className="font-semibold">Kuota bulan ini</h2>
            {usage.isPending ? <Skeleton rows={2} /> : null}
            {usage.isError ? <ErrorState error={usage.error} onRetry={() => usage.refetch()} /> : null}
            {usage.data ? (
              <div className="mt-3 space-y-4 text-sm">
                <p>
                  {Math.round(usage.data.minutes_used)} dari {usage.data.minutes_limit} menit terpakai bulan ini.
                </p>
                <ProgressBar
                  pct={usage.data.minutes_limit ? (usage.data.minutes_used / usage.data.minutes_limit) * 100 : 0}
                  label="Menit transkripsi" />
                <p className="text-zinc-500">
                  Pertanyaan AI hari ini: {usage.data.asks_today} dari {usage.data.asks_limit}.<br />
                  Dokumen knowledge base: {usage.data.docs_count} dari {usage.data.docs_limit}.<br />
                  Paket: {usage.data.plan === 'plus' ? 'Plus (sandbox)' : 'Gratis'} · kuota direset tanggal 1 (UTC).
                </p>
                <Link href="/app/usage" className="font-medium text-teal-800 underline underline-offset-2 dark:text-teal-200">
                  Lihat pemakaian & paket
                </Link>
              </div>
            ) : null}
          </section>

          <section className={cardCls}>
            <h2 className="font-semibold">Mulai cepat</h2>
            <ul className="mt-3 space-y-2 text-sm">
              <li><Link href="/app/live" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Rekam tab + mikrofon</Link> — transkrip live dan tanya saat rapat berjalan.</li>
              <li><Link href="/app/new" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Upload rekaman</Link> — mp3, m4a, wav, mp4, atau webm.</li>
              <li><Link href="/app/private" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Mode Privat</Link> — data tetap di perangkatmu.</li>
              <li><Link href="/app/kb" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Knowledge base</Link> — agar jawaban sesuai konteksmu.</li>
            </ul>
          </section>
        </aside>
      </div>

      <ConfirmDialog
        open={!!toDelete}
        title="Hapus rapat ini?"
        body="Ini menghapus audio, transkrip, dan indeks secara permanen."
        confirmLabel="Hapus permanen"
        danger
        busy={deleteMut.isPending}
        onCancel={() => setToDelete(null)}
        onConfirm={() => toDelete && deleteMut.mutate(toDelete.id)}
      />
    </div>
  );
}
