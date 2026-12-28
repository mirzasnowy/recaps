'use client';
import { Friend } from '@/components/Cast';

import React from 'react';

import { FileAudio, Search, Trash2, ArrowUpRight, AudioLines } from 'lucide-react';
import Link from 'next/link';
import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { RoomIllustration } from '@/components/RoomIllustration';
import { privateStore } from '@/lib/private';
import './dashboard.css';
import { currentUser, apiFetch } from '@/lib/api';
import { useAiSettings } from '@/lib/account-ai';
import { isUnauthorized, messageForError } from '@/lib/errors';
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
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser, retry: false, networkMode: 'always' });
  const ai = useAiSettings(me.isError ? undefined : me.data?.id);
  const model = ai.data?.connection;
  const provider = ai.data?.providers?.find((item) => item.id === model?.provider)?.label;
  const [scope, setScope] = React.useState<'private' | 'cloud'>();
  const [accountCheckTimedOut, setAccountCheckTimedOut] = React.useState(false);
  React.useEffect(() => {
    if (!me.isPending) return;
    const timer = window.setTimeout(() => setAccountCheckTimedOut(true), 1500);
    return () => window.clearTimeout(timer);
  }, [me.isPending]);
  const checkingAccount = me.isPending && !accountCheckTimedOut;
  const cloud = !me.isError && !!me.data && (scope ?? me.data.default_mode) !== 'private';
  const device = useQuery({ queryKey: ['device-library'], queryFn: privateStore.list,
    networkMode: 'always', enabled: !checkingAccount && !cloud, staleTime: 0, gcTime: 0, retry: false });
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
    enabled: cloud,
    queryKey: ['meetings', me.data?.id, term, statusFilter, modeFilter],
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
  const usage = useQuery({ enabled: cloud, queryKey: ['usage'], queryFn: () => apiFetch<Usage>('/usage') });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/meetings/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      setToDelete(null);
      qc.invalidateQueries({ queryKey: ['meetings'] });
      qc.invalidateQueries({ queryKey: ['usage'] });
    },
    onError: (err) => setActionError(messageForError(err)),
  });

  if (checkingAccount) return <div className="stack room" aria-label="Memuat rapat"><Skeleton /></div>;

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
  const notes = device.data?.filter(s => s.title.toLowerCase().includes(search.trim().toLowerCase())) ?? [];
  return (
    <div className="stack room dashboard">
      <header className="dashboard-intro">
        <h1>Rapat saya</h1>
        <div className="spread">
          <p className="muted">{cloud ? 'Rapat baru diproses dan disimpan di akun Recaps.' : 'Rekaman dan catatan baru tersimpan di browser ini.'}</p>
          {me.data && !me.isError ? (
            <div className="storage-choice" role="group" aria-label="Tempat menyimpan rapat">
              <button type="button" aria-pressed={!cloud} onClick={() => setScope('private')}>Perangkat ini</button>
              <button type="button" aria-pressed={cloud} onClick={() => setScope('cloud')}>Cloud Recaps</button>
            </div>
          ) : <Link className="text-action" href="/login?next=/app">Masuk untuk simpan di cloud <ArrowUpRight size={16}/></Link>}
        </div>
        {provider && model?.connected && (
          <p className="hint">AI (BYOK) · {provider} · {model.model}</p>
        )}
      </header>
      {me.isError && !isUnauthorized(me.error) && <Alert kind="info">Cloud sedang tidak terhubung. Kamu tetap bisa bekerja di perangkat ini. <button className="text-action" onClick={()=>me.refetch()}>Coba sambungkan lagi</button></Alert>}
      <div className="meeting-actions">
        {([
          ['upload', cloud ? '/app/new' : '/app/private?start=file', cloud ? 'Unggah rekaman' : 'Buka rekaman', 'Pilih file audio atau video'],
          ['live', cloud ? '/app/live' : '/app/private?start=record', 'Rekam langsung', cloud ? 'Mikrofon atau audio tab' : 'Gunakan mikrofon perangkat'],
          ['private', '/app/private', 'Mode Privat', 'Kelola catatan di browser ini'],
        ] as const).map(([item, href, label, hint]) =>
          <Link href={href} key={item} className="meeting-action">
            <RoomIllustration item={item} />
            <span><strong>{label}</strong><small>{hint}</small></span>
            <ArrowUpRight className="action-arrow" size={18} />
          </Link>)}
      </div>
      <div className="spread dashboard-tools">
        <Link className="text-action" href="/app/private?start=text">Mulai dengan teks <ArrowUpRight size={16}/></Link>
        <Link className="text-action" href="/app/settings?tab=ai">Atur AI <ArrowUpRight size={16}/></Link>
      </div>
      {cloud && usage.data && <QuotaBanner usage={usage.data} />}
      {cloud ? <section className="panel library">
        <div className="spread">
          <h2>Rapat di cloud</h2>
          <Link href="/app/settings?tab=cloud" className="text-action">Salinan di cloud <ArrowUpRight /></Link>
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
      </section> : <section className="panel library">
        <div className="spread">
          <h2>Di perangkat ini</h2>
          {me.data && <Link className="text-action" href="/app/settings?tab=cloud">Salinan di cloud <ArrowUpRight size={16}/></Link>}
        </div>
        {!!device.data?.length && <label className="search mt-4"><Search />
          <input type="search" className={inputCls} aria-label="Cari rapat" placeholder="Cari judul rapat" value={search} onChange={e => setSearch(e.target.value)}/>
        </label>}
        {device.isPending ? <Skeleton /> : device.isError ? <ErrorState error={device.error} onRetry={()=>device.refetch()} /> :
          notes.length ? <ul className="records">{notes.map(s=><li key={s.id}>
            <Link href={'/app/private?open=' + encodeURIComponent(s.id)}><span className="record-symbol"><FileAudio/></span>
              <span><strong>{s.title}</strong><small>{formatDate(s.created_at)} · {s.audio ? 'Rekaman' : 'Catatan'} · {s.segments.length} segmen</small></span>
            </Link>
          </li>)}</ul> : <div className="first-use">
            <Friend index={3} size={85}/>
            <h2>{search ? 'Tidak ada rapat yang cocok' : 'Belum ada catatan rapat'}</h2>
            <p>{search ? 'Coba kata lain.' : 'Pilih salah satu cara di atas untuk membuat catatan pertamamu.'}</p>
          </div>}
      </section>}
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
