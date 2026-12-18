'use client';

import React, { Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import { apiFetch, GOOGLE_LOGIN_URL } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { PublicFooter, PublicHeader } from '@/components/chrome';
import { Alert, btnPrimary, btnSecondary, cardCls, Field, inputCls, Spinner } from '@/components/ui';

function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const verifyToken = params.get('verify_token') || params.get('token');
  const [email, setEmail] = React.useState('');
  const [password, setPassword] = React.useState('');
  const [accept, setAccept] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [verifyState, setVerifyState] = React.useState<'idle' | 'busy' | 'done' | 'error'>('idle');

  React.useEffect(() => {
    if (!verifyToken) return;
    setVerifyState('busy');
    apiFetch('/auth/verify-email', { method: 'POST', body: { token: verifyToken } })
      .then(() => setVerifyState('done'))
      .catch((err) => { setVerifyState('error'); setError(messageForError(err)); });
  }, [verifyToken]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await apiFetch('/auth/register', {
        method: 'POST',
        body: { email: email.trim(), password, accept_terms: accept },
      });
      await qc.invalidateQueries({ queryKey: ['me'] });
      // Bila server langsung membuat sesi, lanjut onboarding; bila belum,
      // /onboarding akan mengarahkan ke login dan pesan verifikasi tampil di sana.
      try {
        await apiFetch('/me');
        router.replace('/onboarding');
      } catch {
        setNotice('Akun dibuat. Cek kotak masukmu untuk verifikasi email, lalu masuk.');
      }
    } catch (err) {
      setError(messageForError(err));
    } finally {
      setBusy(false);
    }
  }

  if (verifyToken) {
    return (
      <div className={`${cardCls} mx-auto w-full max-w-md text-center`}>
        <h1 className="text-2xl font-semibold">Verifikasi email</h1>
        {verifyState === 'busy' ? <Spinner label="Memverifikasi…" /> : null}
        {verifyState === 'done' ? (
          <>
            <div className="mt-4"><Alert kind="success">Email kamu terverifikasi. Selamat datang di Recaps.</Alert></div>
            <Link href="/app" className={`${btnPrimary} mt-6`}>Buka dashboard</Link>
          </>
        ) : null}
        {verifyState === 'error' ? (
          <>
            <div className="mt-4"><Alert kind="error">{error}</Alert></div>
            <Link href="/login" className={`${btnSecondary} mt-6`}>Ke halaman masuk</Link>
          </>
        ) : null}
      </div>
    );
  }

  return (
    <div className={`${cardCls} mx-auto w-full max-w-md`}>
      <h1 className="text-2xl font-semibold">Buat akun</h1>
      <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
        Sudah punya akun? <Link href="/login" className="font-medium text-teal-800 underline underline-offset-2 dark:text-teal-200">Masuk</Link>
      </p>
      {error ? <div className="mt-4"><Alert kind="error">{error}</Alert></div> : null}
      {notice ? (
        <div className="mt-4">
          <Alert kind="success">
            {notice} <Link href="/login" className="font-medium underline underline-offset-2">Masuk</Link>
          </Alert>
        </div>
      ) : null}

      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field id="email" label="Email">
          <input id="email" type="email" required autoComplete="email" className={inputCls}
            value={email} onChange={(e) => setEmail(e.target.value)} placeholder="nama@email.com" />
        </Field>
        <Field id="password" label="Kata sandi" hint="Minimal 10 karakter.">
          <input id="password" type="password" required minLength={10} autoComplete="new-password"
            className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" required checked={accept} onChange={(e) => setAccept(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-teal-700" />
          <span>
            Saya setuju dengan{' '}
            <Link href="/terms" target="_blank" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Syarat Layanan</Link>{' '}
            dan{' '}
            <Link href="/privacy" target="_blank" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Kebijakan Privasi</Link>.
          </span>
        </label>
        <button type="submit" disabled={busy || !accept} className={`${btnPrimary} w-full`}>
          {busy ? 'Membuat akun…' : 'Buat akun'}
        </button>
      </form>

      <div className="my-5 flex items-center gap-3 text-xs text-zinc-500" aria-hidden>
        <span className="h-px flex-1 bg-zinc-200 dark:bg-zinc-700" />atau<span className="h-px flex-1 bg-zinc-200 dark:bg-zinc-700" />
      </div>
      <a href={GOOGLE_LOGIN_URL} className={`${btnSecondary} w-full`}>Lanjutkan dengan Google</a>
      <p className="mt-4 text-xs text-zinc-500">
        Gratis 300 menit transkripsi per bulan. Tanpa kartu kredit.
      </p>
    </div>
  );
}

export default function RegisterPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="flex flex-1 items-start px-4 py-12 sm:items-center">
        <Suspense fallback={<Spinner />}>
          <RegisterForm />
        </Suspense>
      </main>
      <PublicFooter />
    </div>
  );
}
