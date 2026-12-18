'use client';

import React, { Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import { apiFetch, GOOGLE_LOGIN_URL } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { PublicFooter, PublicHeader } from '@/components/chrome';
import { Alert, btnPrimary, btnSecondary, cardCls, Field, inputCls, Spinner } from '@/components/ui';

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const resetToken = params.get('reset_token') || params.get('token');
  const next = params.get('next') || '/app';
  const [mode, setMode] = React.useState<'login' | 'forgot' | 'reset'>(resetToken ? 'reset' : 'login');
  const [email, setEmail] = React.useState('');
  const [password, setPassword] = React.useState('');
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (mode === 'login') {
        await apiFetch('/auth/login', { method: 'POST', body: { email: email.trim(), password } });
        await qc.invalidateQueries({ queryKey: ['me'] });
        router.replace(next.startsWith('/app') || next.startsWith('/onboarding') ? next : '/app');
      } else if (mode === 'forgot') {
        await apiFetch('/auth/forgot-password', { method: 'POST', body: { email: email.trim() } });
        setNotice('Kalau email itu terdaftar, tautan untuk mengatur ulang kata sandi sudah dikirim. Cek kotak masukmu.');
      } else {
        await apiFetch('/auth/reset-password', { method: 'POST', body: { token: resetToken, password } });
        setNotice('Kata sandi berhasil diganti. Masuk dengan kata sandi barumu.');
        setMode('login');
        setPassword('');
      }
    } catch (err) {
      setError(messageForError(err));
    } finally {
      setBusy(false);
    }
  }

  const title = mode === 'login' ? 'Masuk' : mode === 'forgot' ? 'Lupa kata sandi' : 'Atur kata sandi baru';

  return (
    <div className={`${cardCls} mx-auto w-full max-w-md`}>
      <h1 className="text-2xl font-semibold">{title}</h1>
      {mode === 'login' ? (
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
          Belum punya akun? <Link href="/register" className="font-medium text-teal-800 underline underline-offset-2 dark:text-teal-200">Buat akun</Link>
        </p>
      ) : null}
      {error ? <div className="mt-4"><Alert kind="error">{error}</Alert></div> : null}
      {notice ? <div className="mt-4"><Alert kind="success">{notice}</Alert></div> : null}

      <form onSubmit={submit} className="mt-6 space-y-4">
        {mode !== 'reset' ? (
          <Field id="email" label="Email">
            <input id="email" type="email" required autoComplete="email" className={inputCls}
              value={email} onChange={(e) => setEmail(e.target.value)} placeholder="nama@email.com" />
          </Field>
        ) : null}
        {mode !== 'forgot' ? (
          <Field id="password" label={mode === 'reset' ? 'Kata sandi baru' : 'Kata sandi'}
            hint={mode === 'reset' ? 'Minimal 10 karakter.' : undefined}>
            <input id="password" type="password" required minLength={mode === 'reset' ? 10 : undefined}
              autoComplete={mode === 'reset' ? 'new-password' : 'current-password'} className={inputCls}
              value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
        ) : null}
        <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
          {busy ? 'Memproses…' : mode === 'login' ? 'Masuk' : mode === 'forgot' ? 'Kirim tautan reset' : 'Simpan kata sandi baru'}
        </button>
      </form>

      {mode === 'login' ? (
        <>
          <div className="my-5 flex items-center gap-3 text-xs text-zinc-500" aria-hidden>
            <span className="h-px flex-1 bg-zinc-200 dark:bg-zinc-700" />atau<span className="h-px flex-1 bg-zinc-200 dark:bg-zinc-700" />
          </div>
          <a href={GOOGLE_LOGIN_URL} className={`${btnSecondary} w-full`}>Lanjutkan dengan Google</a>
          <button type="button" onClick={() => { setMode('forgot'); setError(null); setNotice(null); }}
            className="mt-4 text-sm text-teal-800 underline underline-offset-2 dark:text-teal-200">
            Lupa kata sandi?
          </button>
        </>
      ) : (
        <button type="button" onClick={() => { setMode('login'); setError(null); setNotice(null); }}
          className="mt-4 text-sm text-teal-800 underline underline-offset-2 dark:text-teal-200">
          Kembali masuk
        </button>
      )}
    </div>
  );
}

export default function LoginPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="flex flex-1 items-start px-4 py-12 sm:items-center">
        <Suspense fallback={<Spinner />}>
          <LoginForm />
        </Suspense>
      </main>
      <PublicFooter />
    </div>
  );
}
