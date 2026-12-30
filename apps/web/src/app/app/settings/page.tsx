'use client';
import { RoomHeading } from '@/components/RoomHeading';

import React from 'react';
import { UserRound, HardDrive, Puzzle, Database, Smartphone, Sparkles, Cloud, ArrowLeft } from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { currentUser, apiFetch, apiFetchBlob, downloadBlob } from '@/lib/api';
import { isUnauthorized, messageForError } from '@/lib/errors';
import { formatDate } from '@/lib/format';
import type { ApiToken, User } from '@/lib/types';
import {
  Alert,
  Badge,
  btnDanger,
  btnPrimary,
  btnSecondary,
  cardCls,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  inputCls,
  Skeleton,
} from '@/components/ui';
import { InstallPrompt } from '@/components/pwa';
import { DeviceAI, useDeviceAI } from '@/components/DeviceAI';
import { setEncryptedKey } from '@/lib/account-ai';
import { DeviceSync } from '@/components/DeviceSync';
import { useOptions } from '@/components/Access';

const AUTO_RECORD_KEY = 'recaps-auto-record';

export default function SettingsPage() {
  const params = useSearchParams();
  const router = useRouter();
  const ai = useDeviceAI();
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser, retry: false, networkMode: 'always' });
  const panes = [
    { id: 'account', name: 'Akun', icon: UserRound },
    { id: 'storage', name: 'Penyimpanan', icon: HardDrive },
    { id: 'ai', name: 'Atur AI', icon: Sparkles },
    { id: 'cloud', name: 'Salinan di cloud', icon: Cloud },
    { id: 'extension', name: 'Ekstensi', icon: Puzzle },
    { id: 'data', name: 'Data saya', icon: Database },
  ];
  const active = panes.find((item) => item.id === params.get('tab')) ?? panes[0];
  const device = active.id === 'ai' || active.id === 'cloud';
  const user = me.isError ? undefined : me.data;
  const note = params.get('open');
  const visible = panes.filter((item) => user || !device || ['ai', 'cloud'].includes(item.id));
  const sections = [
    { label: 'Akun Recaps', ids: ['account', 'storage', 'extension', 'data'] },
    { label: 'Mode Privat', ids: ['ai', 'cloud'] },
  ];
  const disconnected = me.isError && !isUnauthorized(me.error);
  function href(tab: string) {
    const query = new URLSearchParams({ tab });
    if (note) query.set('open', note);
    return '/app/settings?' + query.toString();
  }
  return (
    <div className="stack room settings-room">
      <RoomHeading
        room="settings"
        title="Pengaturan"
        action={
          device ? (
            <Link
              className="text-action settings-back"
              href={'/app/private' + (note ? '?open=' + encodeURIComponent(note) : '')}
            >
              <ArrowLeft size={16} />
              Kembali ke Mode Privat
            </Link>
          ) : undefined
        }
      />
      <div className="prefs">
        <nav aria-label="Bagian pengaturan">
          {sections.map(({ label, ids }) => {
            const items = visible.filter((item) => ids.includes(item.id));
            if (!items.length) return null;
            return (
              <div key={label} className="preference-group">
                <p>{label}</p>
                {items.map((item) => (
                  <button
                    key={item.id}
                    aria-pressed={active.id === item.id}
                    onClick={() => router.push(href(item.id), { scroll: false })}
                  >
                    <item.icon size={17} />
                    {item.name}
                  </button>
                ))}
              </div>
            );
          })}
          <label className="mobile-prefs">
            Bagian pengaturan
            <select
              className={inputCls}
              value={active.id}
              onChange={(e) => router.push(href(e.target.value), { scroll: false })}
            >
              {visible.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        </nav>
        <div className="stack min-w-0">
          {disconnected && device && (
            <Alert kind="warn">
              Cloud tidak terhubung. Pengaturan di perangkat tetap bisa dipakai.{' '}
              <button className="text-action" onClick={() => me.refetch()}>
                Coba lagi
              </button>
            </Alert>
          )}
          {active.id === 'ai' ? (
            <DeviceAI ai={ai} signedIn={!!user} />
          ) : active.id === 'cloud' ? (
            disconnected ? null : (
              <DeviceSync
                key={user?.id || 'guest'}
                user={user}
                loading={me.isPending}
                returnTo={href('cloud')}
              />
            )
          ) : (
            <AccountPanels key={active.id} pane={active.name} />
          )}
        </div>
      </div>
    </div>
  );
}

type AccountSession = {
  id: string;
  created_at: string;
  expires_at: string;
  current: boolean;
  device_label?: string | null;
};

function AccountSessions() {
  const qc = useQueryClient();
  const sessions = useQuery({
    queryKey: ['account-sessions'],
    queryFn: () => apiFetch<{ sessions: AccountSession[] }>('/auth/sessions'),
  });
  const [target, setTarget] = React.useState<AccountSession | 'others' | null>(null);
  const revoke = useMutation({
    mutationFn: (session: AccountSession | 'others') => apiFetch(
      session === 'others' ? '/auth/sessions' : '/auth/sessions/' + session.id,
      { method: 'DELETE' },
    ),
    onSuccess: async () => {
      setTarget(null);
      await qc.invalidateQueries({ queryKey: ['account-sessions'] });
    },
  });
  return (
    <section className={cardCls + ' stack'} aria-label="Sesi masuk">
      <h2 className="font-semibold">Sesi masuk</h2>
      <p className="muted">Lihat sesi browser yang masih aktif dan keluarkan sesi lain.</p>
      {sessions.isPending && <Skeleton rows={2} />}
      {sessions.isError && <ErrorState error={sessions.error} onRetry={() => void sessions.refetch()} />}
      {revoke.isError && <Alert kind="error">{messageForError(revoke.error)}</Alert>}
      {sessions.data?.sessions.some((session) => !session.current) && (
        <div>
          <button className={btnSecondary} onClick={() => { revoke.reset(); setTarget('others'); }}>
            Keluarkan semua sesi lain
          </button>
        </div>
      )}
      {sessions.data?.sessions.map((session) => (
        <div className="flex flex-wrap items-center justify-between gap-2" key={session.id}>
          <div>
            <strong>{session.current ? 'Browser ini' : 'Sesi lain'}</strong>
            <p>{session.device_label || 'Perangkat tidak dikenal'}</p>
            <p className="muted">Masuk {formatDate(session.created_at)}</p>
            <p className="muted">Berakhir {formatDate(session.expires_at)}</p>
          </div>
          {!session.current && (
            <button className={btnSecondary} onClick={() => { revoke.reset(); setTarget(session); }}>
              Keluarkan sesi
            </button>
          )}
        </div>
      ))}
      <ConfirmDialog
        open={!!target} title={target === 'others' ? 'Keluarkan semua sesi lain?' : 'Keluarkan sesi ini?'}
        body={target === 'others'
          ? 'Browser ini tetap masuk. Browser lain harus masuk lagi.'
          : 'Browser tersebut harus masuk lagi untuk membuka ruang kerja.'}
        confirmLabel={target === 'others' ? 'Keluarkan semua sesi lain' : 'Keluarkan sesi'} busy={revoke.isPending}
        onCancel={() => setTarget(null)}
        onConfirm={() => { if (target) revoke.mutate(target); }}
      />
    </section>
  );
}

function AccountPanels({ pane }: { pane: string }) {
  const options = useOptions();
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser });
  const tokens = useQuery({
    queryKey: ['api-tokens'],
    enabled: pane === 'Ekstensi',
    queryFn: async () => {
      const r = await apiFetch<{ items: ApiToken[] } | ApiToken[]>('/api-tokens');
      return (Array.isArray(r) ? r : r.items || []).filter((t) => !t.revoked_at);
    },
  });

  const [notice, setNotice] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [tokenName, setTokenName] = React.useState('Chrome extension');
  const [newToken, setNewToken] = React.useState<string | null>(null);
  const [autoRecord, setAutoRecord] = React.useState('ask');
  const [confirm, setConfirm] = React.useState<null | 'delete-account' | 'delete-data'>(null);
  const [removal, setRemoval] = React.useState('');
  const [editing, setEditing] = React.useState(false);
  const [changing, setChanging] = React.useState(false);
  const [revokeId, setRevokeId] = React.useState<string | null>(null);

  React.useEffect(() => {
    try {
      setAutoRecord(localStorage.getItem(AUTO_RECORD_KEY) || 'ask');
    } catch {
      /* abaikan */
    }
  }, []);

  const patchMut = useMutation({
    mutationFn: (body: Record<string, unknown>) => apiFetch<{ user: User }>('/me', { method: 'PATCH', body }),
    onSuccess: () => {
      setNotice('Pengaturan tersimpan.');
      qc.invalidateQueries({ queryKey: ['me'] });
    },
    onError: (err) => {
      setNotice(null);
      setError(messageForError(err));
      cancelRemoval();
      setRevokeId(null);
    },
  });

  async function changePassword(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (changing) return;
    const form = new FormData(event.currentTarget);
    setError(null);
    setNotice(null);
    setChanging(true);
    try {
      await apiFetch('/auth/change-password', {
        method: 'POST',
        body: { current_password: form.get('current'), password: form.get('new') },
      });
      setNotice('Kata sandi diperbarui. Sesi lain dan token ekstensi sudah dicabut.');
      setEditing(false);
      setNewToken(null);
      void qc.invalidateQueries({ queryKey: ['api-tokens'] });
    } catch (err) {
      setError(messageForError(err));
    } finally {
      setChanging(false);
    }
  }

  const confirmation = me.data?.has_password ? { password: removal } : { email: removal.trim() };
  function cancelRemoval() {
    setRemoval('');
    setConfirm(null);
  }

  async function exportData() {
    setError(null);
    try {
      const blob = await apiFetchBlob('/me/export');
      downloadBlob(blob, 'recaps-data-saya.json');
      setNotice('Ekspor data dimulai. Periksa folder unduhanmu.');
    } catch (err) {
      setError(messageForError(err));
    }
  }

  const deleteDataMut = useMutation({
    mutationFn: () => apiFetch('/me/data', { method: 'DELETE', body: confirmation }),
    onSuccess: () => {
      setConfirm(null);
      setRemoval('');
      setNewToken(null);
      qc.removeQueries({
        predicate: (q) => !['me', 'options', 'api-tokens', 'usage'].includes(String(q.queryKey[0])),
      });
      setNotice('Semua data rapat dan dokumenmu sudah dihapus.');
      qc.invalidateQueries();
    },
    onError: (err) => {
      setNotice(null);
      setError(messageForError(err));
      cancelRemoval();
      setRevokeId(null);
    },
  });
  const deleteAccountMut = useMutation({
    mutationFn: async () => {
      await apiFetch('/me', { method: 'DELETE', body: confirmation });
      if (me.data?.id) await setEncryptedKey(me.data.id).catch(() => {});
    },
    onSuccess: () => {
      qc.clear();
      window.location.replace('/');
    },
    onError: (err) => {
      setNotice(null);
      setError(messageForError(err));
      cancelRemoval();
      setRevokeId(null);
    },
  });
  const createTokenMut = useMutation({
    mutationFn: () =>
      apiFetch<{ id: string; name: string; token: string }>('/api-tokens', {
        method: 'POST',
        body: { name: tokenName.trim() || 'Chrome extension' },
      }),
    onSuccess: (r) => {
      setNewToken(r.token);
      setNotice('Token extension dibuat. Salin sekarang — token hanya ditampilkan sekali.');
      qc.invalidateQueries({ queryKey: ['api-tokens'] });
    },
    onError: (err) => {
      setNotice(null);
      setError(messageForError(err));
      cancelRemoval();
      setRevokeId(null);
    },
  });
  const revokeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/api-tokens/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      setRevokeId(null);
      qc.invalidateQueries({ queryKey: ['api-tokens'] });
    },
    onError: (err) => {
      setNotice(null);
      setError(messageForError(err));
      cancelRemoval();
      setRevokeId(null);
    },
  });

  if (me.isPending) return <Skeleton rows={5} />;
  if (me.isError) return <ErrorState error={me.error} onRetry={() => me.refetch()} />;
  const user = me.data;
  const isSample = options.data?.preview && user.email.endsWith('@recaps.invalid');
  const removalField = (
    <label className="stack mt-4">
      {user.has_password ? (
        'Masukkan kata sandi untuk mengonfirmasi.'
      ) : (
        <span className="break-all">Ketik {user.email} untuk mengonfirmasi.</span>
      )}
      <input
        className={inputCls}
        autoComplete={user.has_password ? 'current-password' : 'off'}
        type={user.has_password ? 'password' : 'email'}
        value={removal}
        onChange={(e) => setRemoval(e.target.value)}
      />
    </label>
  );
  const audioRetention = String(user.audio_retention_days);
  const transcriptRetention =
    user.transcript_retention_days == null ? 'never' : String(user.transcript_retention_days);

  return (
    <>
      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}
      {pane === 'Akun' && (
        <>
          <section className={`${cardCls} space-y-4`} aria-label="Akun">
            <h2 className="user-title">
              <span aria-hidden>{user.email[0].toUpperCase()}</span>Akun
            </h2>
            <p className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium break-all">{isSample ? 'Ruang contoh' : user.email}</span>
              {isSample ? (
                <Badge>Contoh lokal</Badge>
              ) : user.email_verified || options.data?.mail ? (
                <Badge tone={user.email_verified ? 'teal' : 'amber'}>
                  {user.email_verified ? 'Email terverifikasi' : 'Email belum terverifikasi'}
                </Badge>
              ) : null}
              <Badge>Paket {user.plan === 'plus' ? 'Plus' : 'Gratis'}</Badge>
            </p>
            <div className="flex flex-wrap gap-3">
              {user.has_password && (
                <button
                  type="button"
                  className={btnSecondary}
                  aria-expanded={editing}
                  onClick={() => setEditing(!editing)}
                >
                  {editing ? 'Batal' : 'Ganti kata sandi'}
                </button>
              )}
              <Link href="/app/usage" className={btnSecondary}>
                Pemakaian & paket
              </Link>
            </div>
            {editing && (
              <form className="stack appear" onSubmit={changePassword}>
                <Field id="current" label="Kata sandi saat ini">
                  <input
                    name="current"
                    id="current"
                    className={inputCls}
                    type="password"
                    maxLength={256}
                    required
                    autoComplete="current-password"
                  />
                </Field>
                <Field
                  id="new"
                  label="Kata sandi baru"
                  hint="Minimal 10 karakter. Perangkat lain akan keluar dan token ekstensi akan dicabut."
                >
                  <input
                    name="new"
                    id="new"
                    className={inputCls}
                    type="password"
                    required
                    minLength={10}
                    maxLength={256}
                    autoComplete="new-password"
                  />
                </Field>
                <button className={btnPrimary} disabled={changing}>
                  {changing ? 'Menyimpan…' : 'Simpan kata sandi'}
                </button>
              </form>
            )}
          </section>
          {!isSample && <AccountSessions />}
          <section className="panel stack install-panel">
            <h2 className="row">
              <Smartphone />
              Pasang Recaps
            </h2>
            <InstallPrompt />
            <p className="muted">
              Buka menu browser untuk menambahkan Recaps ke layar utama jika perangkatmu mendukungnya.
            </p>
          </section>
        </>
      )}
      {pane === 'Penyimpanan' && (
        <>
          <section className={`${cardCls} space-y-4`} aria-label="Mode dan retensi">
            <h2 className="font-semibold">Penyimpanan</h2>
            <Field id="default-mode" label="Tempat menyimpan rapat baru">
              <select
                id="default-mode"
                className={inputCls}
                value={user.default_mode}
                disabled={patchMut.isPending}
                onChange={(e) => patchMut.mutate({ default_mode: e.target.value })}
              >
                <option value="cloud">Cloud Recaps</option>
                <option value="private">Perangkat ini (Mode Privat)</option>
              </select>
            </Field>
            <Field id="audio-retention" label="Retensi audio di cloud">
              <select
                id="audio-retention"
                className={inputCls}
                value={audioRetention}
                disabled={patchMut.isPending}
                onChange={(e) =>
                  patchMut.mutate({
                    audio_retention_days: Number(e.target.value),
                  })
                }
              >
                <option value="0">Hapus setelah transkripsi</option>
                <option value="30">Hapus audio setelah 30 hari</option>
                {user.plan === 'plus' && <option value="365">Hapus setelah 1 tahun</option>}
                {![0, 30, ...(user.plan === 'plus' ? [365] : [])].includes(user.audio_retention_days) && (
                  <option value={audioRetention}>{audioRetention} hari</option>
                )}
              </select>
            </Field>
            <Field id="transcript-retention" label="Retensi transkrip di cloud">
              <select
                id="transcript-retention"
                className={inputCls}
                value={transcriptRetention}
                disabled={patchMut.isPending}
                onChange={(e) =>
                  patchMut.mutate({
                    ...(e.target.value === 'never'
                      ? { clear_transcript_retention: true }
                      : { transcript_retention_days: Number(e.target.value) }),
                  })
                }
              >
                {!['90', 'never'].includes(transcriptRetention) && (
                  <option value={transcriptRetention}>{transcriptRetention} hari</option>
                )}
                <option value="90">Hapus transkrip otomatis setelah 90 hari</option>
                <option value="never">Tidak pernah (simpan terus)</option>
              </select>
            </Field>
            <p className="hint">
              Perubahan disimpan setelah kamu memilih opsi. Rekaman privat dikelola langsung di browser ini.
            </p>
          </section>
        </>
      )}
      {pane === 'Ekstensi' && (
        <>
          <section className={`${cardCls} space-y-4`} aria-label="Token extension">
            <h2 className="font-semibold">Token ekstensi</h2>
            <p className="text-sm text-zinc-600 dark:text-zinc-300">
              Token berlaku 30 hari untuk rapat live yang dibuat lewat ekstensi. Tempel token di opsi
              ekstensi Chrome. Untuk membuat token, masuk dalam 5 menit terakhir.
              Token ditampilkan sekali saja; simpan di tempat aman.
            </p>
            {newToken ? (
              <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/40">
                <p className="text-sm font-medium">Token barumu (hanya tampil sekali):</p>
                <p className="mt-2 break-all rounded-lg bg-white p-3 font-mono text-sm dark:bg-zinc-900">
                  {newToken}
                </p>
                <div className="mt-3 flex gap-2">
                  <button
                    type="button"
                    className={btnPrimary}
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(newToken);
                        setNotice('Token tersalin.');
                      } catch {
                        setError('Gagal menyalin token. Salin manual dari kotak di atas.');
                      }
                    }}
                  >
                    Salin token
                  </button>
                  <button type="button" className={btnSecondary} onClick={() => setNewToken(null)}>
                    Sudah saya simpan
                  </button>
                </div>
              </div>
            ) : null}
            <form
              className="flex flex-col gap-2 sm:flex-row"
              onSubmit={(e) => {
                e.preventDefault();
                createTokenMut.mutate();
              }}
            >
              <div className="flex-1">
                <label htmlFor="token-name" className="sr-only">
                  Nama token
                </label>
                <input
                  id="token-name"
                  className={inputCls}
                  value={tokenName}
                  maxLength={80}
                  onChange={(e) => setTokenName(e.target.value)}
                  placeholder="Nama token"
                />
              </div>
              <button type="submit" className={btnPrimary} disabled={createTokenMut.isPending}>
                {createTokenMut.isPending ? 'Membuat…' : 'Buat token extension'}
              </button>
            </form>
            {tokens.isPending ? <Skeleton rows={2} /> : null}
            {tokens.isError ? <ErrorState error={tokens.error} onRetry={() => tokens.refetch()} /> : null}
            {tokens.data && tokens.data.length === 0 ? (
              <EmptyState>Belum ada token extension.</EmptyState>
            ) : null}
            <ul className="space-y-2">
              {(tokens.data || []).map((t) => (
                <li
                  key={t.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800"
                >
                  <span>
                    <span className="font-medium">{t.name}</span>
                    <span className="block text-xs text-zinc-500">
                      Dibuat {formatDate(t.created_at)}
                      {t.expires_at && ` · kedaluwarsa ${formatDate(t.expires_at)}`}
                      {t.last_used_at
                        ? ` · terakhir dipakai ${formatDate(t.last_used_at)}`
                        : ' · belum pernah dipakai'}
                    </span>
                  </span>
                  <button
                    type="button"
                    onClick={() => setRevokeId(t.id)}
                    className="rounded-lg px-2 py-1 text-red-700 hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-red-600 dark:text-red-300 dark:hover:bg-red-950"
                  >
                    Cabut
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <section className="panel">
            <Field
              id="auto-record"
              label="Rekam otomatis (extension)"
              hint="Disimpan di browser ini. Periksa juga pengaturan di ekstensi sebelum rapat."
            >
              <select
                id="auto-record"
                className={inputCls}
                value={autoRecord}
                onChange={(e) => {
                  setAutoRecord(e.target.value);
                  try {
                    localStorage.setItem(AUTO_RECORD_KEY, e.target.value);
                  } catch {
                    /* abaikan */
                  }
                  setNotice('Preferensi rekam otomatis tersimpan di browser ini.');
                }}
              >
                <option value="ask">Tanya dulu setiap kali (default)</option>
                <option value="auto">Mulai otomatis di domain yang saya pilih</option>
              </select>
            </Field>
          </section>
        </>
      )}
      {pane === 'Data saya' && (
        <>
          <section className={`${cardCls} space-y-4`} aria-label="Data saya">
            <h2 className="font-semibold">Data saya</h2>
            <p className="text-sm text-zinc-600 dark:text-zinc-300">
              Ekspor berisi data akun, rapat, transkrip, ringkasan, dan dokumenmu dalam JSON. Data mode Privat
              tersimpan di browser dan diekspor dari halaman mode Privat.
            </p>
            <div className="flex flex-wrap gap-3">
              <button type="button" className={btnSecondary} onClick={exportData}>
                Ekspor semua data saya
              </button>
              <button
                type="button"
                className={btnDanger}
                onClick={() => {
                  setRemoval('');
                  setConfirm('delete-data');
                }}
              >
                Hapus semua data saya
              </button>
            </div>
          </section>

          <section className="panel" aria-label="Hapus akun">
            <h2 className="font-semibold dark:text-white">Hapus akun</h2>
            <p className="mt-2 text-sm removal-warning">
              Akun dan data di cloud akan dihapus permanen. Tindakan ini tidak bisa dibatalkan.
            </p>
            <button
              type="button"
              className={`${btnDanger} mt-4`}
              onClick={() => {
                setRemoval('');
                setConfirm('delete-account');
              }}
            >
              Hapus akun saya
            </button>
          </section>
        </>
      )}
      <ConfirmDialog
        open={confirm === 'delete-data'}
        title="Hapus semua data?"
        body={
          <>
            <p>
              Semua rapat, dokumen, dan salinan di cloud dihapus permanen. Akun dan catatan di browser ini
              tetap ada.
            </p>
            {removalField}
          </>
        }
        confirmLabel="Hapus semua data"
        danger
        busy={deleteDataMut.isPending}
        onCancel={cancelRemoval}
        onConfirm={() => deleteDataMut.mutate()}
      />
      <ConfirmDialog
        open={confirm === 'delete-account'}
        title="Hapus akun ini?"
        body={
          <>
            <p className="removal-warning">
              Semua rapat, dokumen, dan salinan di cloud akan dihapus bersama akunmu. Catatan di browser ini
              tetap ada.
            </p>
            {removalField}
          </>
        }
        confirmLabel="Hapus akun permanen"
        danger
        busy={deleteAccountMut.isPending}
        onCancel={cancelRemoval}
        onConfirm={() => deleteAccountMut.mutate()}
      />
      <ConfirmDialog
        open={!!revokeId}
        title="Cabut token ini?"
        body="Extension yang memakai token ini langsung tidak bisa masuk lagi."
        confirmLabel="Cabut token"
        danger
        busy={revokeMut.isPending}
        onCancel={() => setRevokeId(null)}
        onConfirm={() => revokeId && revokeMut.mutate(revokeId)}
      />
    </>
  );
}
