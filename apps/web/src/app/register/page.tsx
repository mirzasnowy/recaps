'use client';

import React, { Suspense } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { errorCodeOf, messageForError } from '@/lib/errors';
import { SignInChoices, useOptions } from '@/components/Access';
import { Entry } from '@/components/chrome';
import { Alert, btnPrimary, btnSecondary, Field, inputCls, Spinner } from '@/components/ui';

function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const options = useOptions(true);
  const verified = React.useRef('');
  const verifyToken = params.get('verify_token') || params.get('token');
  const checkEmail = params.get('check_email') === '1';
  const [email, setEmail] = React.useState('');
  const [visible, setVisible] = React.useState(false);
  const [password, setPassword] = React.useState('');
  const [accept, setAccept] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [verifyState, setVerifyState] = React.useState<'idle' | 'busy' | 'done' | 'error'>('idle');

  React.useEffect(() => {
    if (!verifyToken || verified.current === verifyToken) return;
    verified.current = verifyToken;
    setVerifyState('busy');
    apiFetch('/auth/verify-email', { method: 'POST', body: { token: verifyToken } })
      .then(() => {
        void qc.invalidateQueries({ queryKey: ['me'] });
        setVerifyState('done');
      })
      .catch((err) => {
        setVerifyState('error');
        setError(messageForError(err));
      });
  }, [verifyToken, qc]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await apiFetch<{ verification_required?: boolean }>('/auth/register', {
        method: 'POST',
        body: { email: email.trim(), password, accept_terms: accept },
      });
      qc.clear();
      setPassword('');
      router.replace(result.verification_required === false ? '/onboarding' : '/register?check_email=1');
    } catch (err) {
      const code = errorCodeOf(err);
      if (code === 'registration_closed' || code === 'registration_full') {
        qc.setQueryData(['options'], { ...options.data, registration_open: false,
          registration_remaining: code === 'registration_full' ? 0 : null });
        setPassword('');
      } else {
        setError(messageForError(err));
      }
    } finally {
      setBusy(false);
    }
  }

  if (verifyToken) {
    return (
      <div className="step auth">
        <h1>Verifikasi email</h1>
        {verifyState === 'busy' ? <Spinner label="Memverifikasi…" /> : null}
        {verifyState === 'done' ? (
          <>
            <div className="mt-4">
              <Alert kind="success">Email kamu terverifikasi. Selamat datang di Recaps.</Alert>
            </div>
            <Link href="/login?next=/onboarding" className={`${btnPrimary} mt-6`}>
              Masuk ke Recaps
            </Link>
          </>
        ) : null}
        {verifyState === 'error' ? (
          <>
            <div className="mt-4">
              <Alert kind="error">{error}</Alert>
            </div>
            <Link href="/login" className={`${btnSecondary} mt-6`}>
              Ke halaman masuk
            </Link>
          </>
        ) : null}
      </div>
    );
  }

  if (checkEmail) {
    return (
      <div className="step auth">
        <h1>Cek email verifikasi</h1>
        <p className="auth-lead">Buka tautan dari Recaps di kotak masuk atau spam. Setelah satu jam, reservasi berakhir dan kamu bisa daftar lagi.</p>
        <Link href="/login?next=/onboarding" className={`${btnPrimary} mt-6`}>Masuk setelah verifikasi</Link>
      </div>
    );
  }

  if (options.isPending) return <Spinner label="Memeriksa pendaftaran…" />;
  if (!options.isSuccess || options.data.registration_open !== true) {
    const closed = options.isSuccess && options.data.registration_open === false;
    const full = closed && options.data.registration_remaining === 0;
    return (
      <div className="step auth">
        <h1>{full ? 'Kursi beta penuh' : closed ? 'Pendaftaran ditutup' : 'Status pendaftaran belum tersedia'}</h1>
        {full && <p>Sisa 0 dari {options.data.registration_limit} kursi</p>}
        <p className="auth-lead">
          {closed
            ? 'Masuk dengan akun yang sudah ada atau gunakan Mode Privat tanpa akun.'
            : 'Kami belum bisa memeriksa apakah pendaftaran dibuka.'}
        </p>
        {!closed && (
          <button className={btnSecondary} onClick={() => void options.refetch()} disabled={options.isFetching}>
            Coba lagi
          </button>
        )}
        <Link href="/login" className={`${btnPrimary} mt-4 w-full`}>Masuk ke akun</Link>
        <p className="auth-switch">
          <Link href="/app">Lanjutkan tanpa akun</Link>
        </p>
      </div>
    );
  }

  return (
    <div className="step auth">
      <h1>Buat akun Recaps</h1>
      {options.data.registration_remaining != null && (
        <p role="status">Sisa {options.data.registration_remaining} dari {options.data.registration_limit} kursi</p>
      )}
      <p className="auth-lead">Verifikasi email dalam 1 jam untuk mengamankan kursimu.
        {options.data.plans?.free && (' Kredit Gratis satu kali mencakup ' +
          options.data.plans.free.minutes_per_month + ' menit transkripsi dan ' +
          options.data.plans.free.asks_per_day + ' permintaan AI.')}</p>
      {error ? (
        <div className="mt-4">
          <Alert kind="error">{error}</Alert>
        </div>
      ) : null}

      <form onSubmit={submit} className="auth-fields">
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
        <Field id="password" label="Kata sandi">
          <div className="password">
            <input
              id="password"
              type={visible ? 'text' : 'password'}
              required
              placeholder="Minimal 10 karakter"
              minLength={10}
              maxLength={256}
              autoComplete="new-password"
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
        <label className="agreement">
          <input
            type="checkbox"
            required
            checked={accept}
            onChange={(e) => setAccept(e.target.checked)}
            className="mt-0.5 h-4 w-4"
          />
          <span>
            Saya setuju dengan{' '}
            <Link
              href="/terms"
              target="_blank"
              className="text-teal-800 underline underline-offset-2 dark:text-teal-200"
            >
              Syarat Layanan
            </Link>{' '}
            dan{' '}
            <Link
              href="/privacy"
              target="_blank"
              className="text-teal-800 underline underline-offset-2 dark:text-teal-200"
            >
              Kebijakan Privasi
            </Link>
            .
          </span>
        </label>
        <button type="submit" disabled={busy || !accept} className={`${btnPrimary} w-full`}>
          {busy ? 'Membuat akun…' : 'Buat akun'}
        </button>
      </form>

      <SignInChoices registration />
      <p className="auth-switch">
        Sudah punya akun? <Link href="/login">Masuk</Link>
      </p>
    </div>
  );
}

export default function RegisterPage() {
  return (
    <Entry pose="think">
      <Suspense fallback={<Spinner />}>
        <RegisterForm />
      </Suspense>
    </Entry>
  );
}
