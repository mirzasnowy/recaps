'use client';

import React from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, apiFetchBlob, downloadBlob } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatDate } from '@/lib/format';
import type { ApiToken, User } from '@/lib/types';
import {
  Alert, Badge, btnDanger, btnPrimary, btnSecondary, cardCls, ConfirmDialog, EmptyState,
  ErrorState, Field, inputCls, Skeleton,
} from '@/components/ui';
import { InstallPrompt } from '@/components/pwa';

const AUTO_RECORD_KEY = 'recaps-auto-record';

export default function SettingsPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ['me'], queryFn: () => apiFetch<User>('/me') });
  const tokens = useQuery({
    queryKey: ['api-tokens'],
    queryFn: async () => {
      const r = await apiFetch<{ items: ApiToken[] } | ApiToken[]>('/api-tokens');
      return Array.isArray(r) ? r : r.items || [];
    },
  });

  const [notice, setNotice] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [tokenName, setTokenName] = React.useState('Chrome extension');
  const [newToken, setNewToken] = React.useState<string | null>(null);
  const [autoRecord, setAutoRecord] = React.useState('ask');
  const [confirm, setConfirm] = React.useState<null | 'delete-account' | 'delete-data'>(null);
  const [revokeId, setRevokeId] = React.useState<string | null>(null);

  React.useEffect(() => {
    try { setAutoRecord(localStorage.getItem(AUTO_RECORD_KEY) || 'ask'); } catch { /* abaikan */ }
  }, []);

  const patchMut = useMutation({
    mutationFn: (body: Record<string, unknown>) => apiFetch<User>('/me', { method: 'PATCH', body }),
    onSuccess: () => { setNotice('Pengaturan tersimpan.'); qc.invalidateQueries({ queryKey: ['me'] }); },
    onError: (err) => setError(messageForError(err)),
  });

  async function changePassword() {
    if (!me.data) return;
    setError(null);
    try {
      await apiFetch('/auth/forgot-password', { method: 'POST', body: { email: me.data.email } });
      setNotice('Tautan untuk mengganti kata sandi sudah dikirim ke emailmu. Sesi lama akan dicabut setelah kata sandi diganti.');
    } catch (err) {
      setError(messageForError(err));
    }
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
    mutationFn: () => apiFetch('/me/data', { method: 'DELETE' }),
    onSuccess: () => {
      setConfirm(null);
      setNotice('Semua data rapat dan dokumenmu sudah dihapus.');
      qc.invalidateQueries();
    },
    onError: (err) => setError(messageForError(err)),
  });
  const deleteAccountMut = useMutation({
    mutationFn: () => apiFetch('/me', { method: 'DELETE' }),
    onSuccess: () => { qc.clear(); router.replace('/'); },
    onError: (err) => setError(messageForError(err)),
  });
  const createTokenMut = useMutation({
    mutationFn: () => apiFetch<{ id: string; name: string; token: string }>('/api-tokens', {
      method: 'POST', body: { name: tokenName.trim() || 'Chrome extension' },
    }),
    onSuccess: (r) => {
      setNewToken(r.token);
      setNotice('Token extension dibuat. Salin sekarang — token hanya ditampilkan sekali.');
      qc.invalidateQueries({ queryKey: ['api-tokens'] });
    },
    onError: (err) => setError(messageForError(err)),
  });
  const revokeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/api-tokens/${id}`, { method: 'DELETE' }),
    onSuccess: () => { setRevokeId(null); qc.invalidateQueries({ queryKey: ['api-tokens'] }); },
    onError: (err) => setError(messageForError(err)),
  });

  if (me.isPending) return <Skeleton rows={5} />;
  if (me.isError) return <ErrorState error={me.error} onRetry={() => me.refetch()} />;
  const user = me.data;
  const audioRetention = user.audio_retention_days >= 3650 ? 'forever' : String(user.audio_retention_days);
  const transcriptRetention = user.transcript_retention_days == null ? 'never' : String(user.transcript_retention_days);

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold">Pengaturan</h1>
      {notice ? <Alert kind="success">{notice}</Alert> : null}
      {error ? <Alert kind="error">{error}</Alert> : null}

      <section aria-label="Aplikasi" className="space-y-3">
        <h2 className="font-semibold">Aplikasi</h2>
        <InstallPrompt />
        <p className="text-sm text-zinc-600 dark:text-zinc-300">
          Recaps bisa diinstall sebagai aplikasi (PWA) di HP dan desktop: buka dari layar
          utama, dan mode Privat tetap bisa dipakai saat offline. Bila tombol install tidak
          muncul, aplikasi mungkin sudah terinstall atau browser belum mendukungnya.
        </p>
      </section>

      <section className={`${cardCls} space-y-4`} aria-label="Akun">
        <h2 className="font-semibold">Akun</h2>
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-medium">{user.email}</span>
          <Badge tone={user.email_verified ? 'teal' : 'amber'}>
            {user.email_verified ? 'Email terverifikasi' : 'Email belum terverifikasi'}
          </Badge>
          <Badge>Paket {user.plan === 'plus' ? 'Plus (sandbox)' : 'Gratis'}</Badge>
        </p>
        <div className="flex flex-wrap gap-3">
          <button type="button" className={btnSecondary} onClick={changePassword}>Ganti kata sandi</button>
          <Link href="/app/usage" className={btnSecondary}>Pemakaian & paket</Link>
        </div>
        <p className="text-xs text-zinc-500">
          Ganti kata sandi memakai tautan aman yang dikirim ke emailmu.
        </p>
      </section>

      <section className={`${cardCls} space-y-4`} aria-label="Mode dan retensi">
        <h2 className="font-semibold">Mode & retensi</h2>
        <Field id="default-mode" label="Mode default">
          <select id="default-mode" className={inputCls} value={user.default_mode}
            disabled={patchMut.isPending}
            onChange={(e) => patchMut.mutate({ default_mode: e.target.value })}>
            <option value="cloud">Cloud (disarankan, hasil terbaik)</option>
            <option value="private">Privat (data tetap di perangkatmu, hasil lebih terbatas)</option>
          </select>
        </Field>
        <Field id="audio-retention" label="Retensi audio">
          <select id="audio-retention" className={inputCls} value={audioRetention}
            disabled={patchMut.isPending}
            onChange={(e) => patchMut.mutate({
              audio_retention_days: e.target.value === 'forever' ? 36500 : Number(e.target.value),
            })}>
            <option value="0">Hapus audio otomatis setelah transkrip jadi (disarankan)</option>
            <option value="30">Hapus audio setelah 30 hari</option>
            <option value="forever">Simpan terus</option>
          </select>
        </Field>
        <Field id="transcript-retention" label="Retensi transkrip">
          <select id="transcript-retention" className={inputCls} value={transcriptRetention}
            disabled={patchMut.isPending}
            onChange={(e) => patchMut.mutate({
              transcript_retention_days: e.target.value === 'never' ? null : Number(e.target.value),
            })}>
            <option value="90">Hapus transkrip otomatis setelah 90 hari</option>
            <option value="never">Tidak pernah (simpan terus)</option>
          </select>
        </Field>
        <Field id="auto-record" label="Rekam otomatis (extension)"
          hint="Preferensi ini tersimpan di browser ini dan dibaca extension. Rekaman tidak pernah dimulai diam-diam: banner rekaman selalu tampil.">
          <select id="auto-record" className={inputCls} value={autoRecord}
            onChange={(e) => {
              setAutoRecord(e.target.value);
              try { localStorage.setItem(AUTO_RECORD_KEY, e.target.value); } catch { /* abaikan */ }
              setNotice('Preferensi rekam otomatis tersimpan di browser ini.');
            }}>
            <option value="ask">Tanya dulu setiap kali (default)</option>
            <option value="auto">Mulai otomatis di domain yang saya pilih</option>
          </select>
        </Field>
      </section>

      <section className={`${cardCls} space-y-4`} aria-label="Token extension">
        <h2 className="font-semibold">Token extension</h2>
        <p className="text-sm text-zinc-600 dark:text-zinc-300">
          Token dipakai Chrome extension untuk masuk sebagai kamu. Tempel token di halaman opsi extension.
          Token ditampilkan sekali saja; server hanya menyimpan hash-nya.
        </p>
        {newToken ? (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/40">
            <p className="text-sm font-medium">Token barumu (hanya tampil sekali):</p>
            <p className="mt-2 break-all rounded-lg bg-white p-3 font-mono text-sm dark:bg-zinc-900">{newToken}</p>
            <div className="mt-3 flex gap-2">
              <button type="button" className={btnPrimary}
                onClick={async () => {
                  try { await navigator.clipboard.writeText(newToken); setNotice('Token tersalin.'); }
                  catch { setError('Gagal menyalin token. Salin manual dari kotak di atas.'); }
                }}>
                Salin token
              </button>
              <button type="button" className={btnSecondary} onClick={() => setNewToken(null)}>
                Sudah saya simpan
              </button>
            </div>
          </div>
        ) : null}
        <form className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(e) => { e.preventDefault(); createTokenMut.mutate(); }}>
          <div className="flex-1">
            <label htmlFor="token-name" className="sr-only">Nama token</label>
            <input id="token-name" className={inputCls} value={tokenName} maxLength={80}
              onChange={(e) => setTokenName(e.target.value)} placeholder="Nama token" />
          </div>
          <button type="submit" className={btnPrimary} disabled={createTokenMut.isPending}>
            {createTokenMut.isPending ? 'Membuat…' : 'Buat token extension'}
          </button>
        </form>
        {tokens.isPending ? <Skeleton rows={2} /> : null}
        {tokens.isError ? <ErrorState error={tokens.error} onRetry={() => tokens.refetch()} /> : null}
        {tokens.data && tokens.data.length === 0 ? <EmptyState>Belum ada token extension.</EmptyState> : null}
        <ul className="space-y-2">
          {(tokens.data || []).map((t) => (
            <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800">
              <span>
                <span className="font-medium">{t.name}</span>
                <span className="block text-xs text-zinc-500">
                  Dibuat {formatDate(t.created_at)}
                  {t.last_used_at ? ` · terakhir dipakai ${formatDate(t.last_used_at)}` : ' · belum pernah dipakai'}
                </span>
              </span>
              <button type="button" onClick={() => setRevokeId(t.id)}
                className="rounded-lg px-2 py-1 text-red-700 hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-red-600 dark:text-red-300 dark:hover:bg-red-950">
                Cabut
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className={`${cardCls} space-y-4`} aria-label="Data saya">
        <h2 className="font-semibold">Data saya</h2>
        <p className="text-sm text-zinc-600 dark:text-zinc-300">
          Ekspor berisi data akun, rapat, transkrip, ringkasan, dan dokumenmu dalam JSON.
          Data mode Privat tersimpan di browser dan diekspor dari halaman mode Privat.
        </p>
        <div className="flex flex-wrap gap-3">
          <button type="button" className={btnSecondary} onClick={exportData}>Ekspor semua data saya</button>
          <button type="button" className={btnDanger} onClick={() => setConfirm('delete-data')}>
            Hapus semua data saya
          </button>
        </div>
      </section>

      <section className="rounded-2xl border border-red-200 bg-red-50 p-5 dark:border-red-900 dark:bg-red-950/30" aria-label="Hapus akun">
        <h2 className="font-semibold text-red-900 dark:text-red-100">Hapus akun</h2>
        <p className="mt-1 text-sm text-red-800 dark:text-red-200">
          Menghapus akun beserta semua data secara permanen. Tindakan ini tidak bisa dibatalkan.
        </p>
        <button type="button" className={`${btnDanger} mt-4`} onClick={() => setConfirm('delete-account')}>
          Hapus akun saya
        </button>
      </section>

      <ConfirmDialog
        open={confirm === 'delete-data'}
        title="Hapus semua data?"
        body="Semua rapat, transkrip, ringkasan, dokumen, dan indeksmu dihapus permanen. Akunmu tetap ada."
        confirmLabel="Hapus semua data"
        danger
        busy={deleteDataMut.isPending}
        onCancel={() => setConfirm(null)}
        onConfirm={() => deleteDataMut.mutate()}
      />
      <ConfirmDialog
        open={confirm === 'delete-account'}
        title="Hapus akun ini?"
        body="Akun dan semua datamu dihapus permanen, termasuk audio, transkrip, dokumen, dan indeks. Ini tidak bisa dibatalkan."
        confirmLabel="Hapus akun permanen"
        danger
        busy={deleteAccountMut.isPending}
        onCancel={() => setConfirm(null)}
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
    </div>
  );
}
