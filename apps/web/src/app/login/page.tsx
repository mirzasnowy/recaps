'use client';

import React, { Suspense } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { errorCodeOf, messageForError } from '@/lib/errors';
import { rememberEmailWait, verificationPage } from '@/lib/email-verification';
import { useOptions, SignInChoices } from '@/components/Access';
import { Entry } from '@/components/chrome';
import { Alert, btnPrimary, Field, inputCls, Spinner } from '@/components/ui';

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const resetToken = params.get('reset_token') || params.get('token');
  const options = useOptions();
  const candidate = params.get('next') || '/app';
  const next = /^\/(app(?:\/[\w-]+)*|onboarding)(?:\?[^#]*)?$/.test(candidate) ? candidate : '/app';
  const reasons: Record<string,string> = {
    '/app/live':'Masuk untuk merekam dan membuat transkrip di cloud. Kamu juga bisa merekam tanpa akun di perangkat ini.',
    '/app/new':'Masuk untuk mengunggah ke cloud. Tanpa akun, kamu bisa membuka file di perangkat.',
    '/app/kb':'Masuk untuk membuka dokumen referensi milikmu.',
    '/app/usage':'Masuk untuk melihat sisa kuota dan pilihan paket.',
    '/app/settings':'Masuk untuk mengelola akun dan penyimpanan cloud.',
    '/app/settings?tab=cloud':'Masuk untuk menyalin catatan pilihanmu ke akun ini.',
    '/app/private':'Masuk untuk membuka salinan di cloud. Arsip lokal tetap di browser ini.',
  };
  const [mode, setMode] = React.useState<'login' | 'forgot' | 'reset'>(
    resetToken ? 'reset' : 'login',
  );
  const [email, setEmail] = React.useState('');
  const [visible, setVisible] = React.useState(false);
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
        qc.clear();
        router.replace(next);
      } else if (mode === 'forgot') {
        await apiFetch('/auth/forgot-password', { method: 'POST', body: { email: email.trim() } });
        setNotice(
          'Kalau email itu terdaftar, tautan untuk mengatur ulang kata sandi sudah dikirim. Cek kotak masukmu.',
        );
      } else {
        await apiFetch('/auth/reset-password', {
          method: 'POST',
          body: { token: resetToken, password },
        });
        qc.clear();
        router.replace('/login');
        setNotice('Kata sandi berhasil diganti. Masuk dengan kata sandi barumu.');
        setMode('login');
        setVisible(false);
        setPassword('');
      }
    } catch (err) {
      if (errorCodeOf(err) === 'email_verification_required') {
        rememberEmailWait(true);
        router.replace(verificationPage);
      } else setError(messageForError(err));
    } finally {
      setBusy(false);
    }
  }

  const title =
    mode === 'login'
      ? 'Masuk ke Recaps'
      : mode === 'forgot'
        ? 'Lupa kata sandi'
        : 'Atur kata sandi baru';

  return (
    <div className="step auth" key={mode}>
      <h1>{title}</h1>
      {mode !== 'login' && (
        <p className="hint">
          {mode === 'forgot'
            ? 'Masukkan email akunmu untuk menerima tautan yang berlaku satu jam.'
            : 'Sesi dan token ekstensi lama akan dicabut setelah kata sandi berubah.'}
        </p>
      )}
      {mode === 'login' && <p className="auth-lead">{reasons[next.split('&')[0]] || reasons[next.split('?')[0]] || (next.startsWith('/app/m/') ? 'Masuk dengan akun pemilik untuk membuka rapat ini.' : 'Lanjutkan dari catatan rapat terakhirmu.')}</p>}
      {error ? (
        <div className="mt-4">
          <Alert kind="error">{error}</Alert>
        </div>
      ) : null}
      {notice ? (
        <div className="mt-4">
          <Alert kind="success">{notice}</Alert>
        </div>
      ) : null}

      {mode === 'forgot' && options.data?.mail === false ? (
        <div className="auth-message">
          <p>
            Pengiriman email belum aktif. Jika masih masuk di perangkat lain, ganti kata sandi lewat
            Pengaturan. Jika tidak, hubungi pengelola server.
          </p>
          <Link href="/app/settings" className="button secondary">
            Buka Pengaturan
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="auth-fields">
          {mode !== 'reset' ? (
            <Field id="email" label="Email">
              <input
                id="email"
                type="email"
                required
                autoComplete="email"
                className={inputCls}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="nama@email.com"
              />
            </Field>
          ) : null}
          {mode !== 'forgot' ? (
            <Field
              id="password"
              label={mode === 'reset' ? 'Kata sandi baru' : 'Kata sandi'}
              hint={mode === 'reset' ? 'Minimal 10 karakter.' : undefined}
            >
              <div className="password">
                <input
                  id="password"
                  placeholder={mode === 'reset' ? 'Minimal 10 karakter' : 'Masukkan kata sandi'}
                  aria-describedby={mode === 'reset' ? 'password-hint' : undefined}
                  maxLength={256}
                  type={visible ? 'text' : 'password'}
                  required
                  minLength={mode === 'reset' ? 10 : undefined}
                  autoComplete={mode === 'reset' ? 'new-password' : 'current-password'}
                  className={inputCls}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  type="button"
                  aria-pressed={visible}
                  aria-label="Tampilkan kata sandi"
                  onClick={() => setVisible(!visible)}
                >
                  {visible ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </Field>
          ) : null}
          <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
            {busy
              ? 'Memproses…'
              : mode === 'login'
                ? 'Masuk'
                : mode === 'forgot'
                  ? 'Kirim tautan reset'
                  : 'Simpan kata sandi baru'}
          </button>
        </form>
      )}

      {mode === 'login' ? (
        <>
          <SignInChoices />
          <button
            type="button"
            onClick={() => {
              setMode('forgot');
              setError(null);
              setNotice(null);
            }}
            className="auth-forgot"
          >
            Lupa kata sandi?
          </button>
          {options.isSuccess && options.data.registration_open === true && (
            <p className="auth-switch">
              Belum punya akun? <Link href="/register">Buat akun</Link>
            </p>
          )}
        </>
      ) : (
        <button
          type="button"
          onClick={() => {
            setMode('login');
            if (resetToken) router.replace('/login');
            setPassword('');
            setVisible(false);
            setError(null);
            setNotice(null);
          }}
          className="auth-return"
        >
          Kembali masuk
        </button>
      )}
    </div>
  );
}

export default function LoginPage() {
  return (
    <Entry pose="listen">
      <Suspense fallback={<Spinner />}>
        <LoginForm />
      </Suspense>
    </Entry>
  );
}
