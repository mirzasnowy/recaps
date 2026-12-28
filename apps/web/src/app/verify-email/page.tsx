'use client';

import { Suspense, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useMutation, useQuery } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { rememberEmailWait, useWaitingForEmail, verificationPage } from '@/lib/email-verification';
import { errorCodeOf, messageForError } from '@/lib/errors';
import { Entry } from '@/components/chrome';
import { Alert, btnPrimary, btnSecondary, Field, inputCls, Spinner } from '@/components/ui';

type Status = { status: 'waiting' | 'verified' | 'signed_in' | 'expired' | 'unknown' };

function EmailVerification() {
  const params = useSearchParams();
  const router = useRouter();
  const pending = useWaitingForEmail();
  const token = params.get('token') || params.get('verify_token');
  const tried = useRef('');
  const [result, setResult] = useState<'waiting' | 'verified' | 'checking'>('waiting');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [form, setForm] = useState<'resend' | 'renew' | null>(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [accept, setAccept] = useState(false);
  const [cooldown, setCooldown] = useState(false);
  const [renewNeeded, setRenewNeeded] = useState(false);
  const status = useQuery({
    queryKey: ['verification-state'],
    queryFn: () => apiFetch<Status>('/auth/verification-status'),
    enabled: !token,
    staleTime: 0,
    refetchOnWindowFocus: true,
    refetchInterval: (query) => pending && !['verified', 'signed_in', 'expired'].includes(
      query.state.data?.status || '',
    ) ? 12000 : false,
  });

  useEffect(() => {
    if (!token || tried.current === token) return;
    tried.current = token;
    setError('');
    setResult('checking');
    apiFetch<{ matches_pending?: boolean }>('/auth/verify-email', {
      method: 'POST', body: { token },
    }).then((data) => {
      if (data.matches_pending === false) {
        setResult('waiting');
        setError('Tautan ini memverifikasi akun lain. Browser ini masih menunggu email akun awal.');
        router.replace(verificationPage);
        return;
      }
      rememberEmailWait(false);
      setResult('verified');
      router.replace(verificationPage);
    }).catch((err) => {
      setResult('waiting');
      setError(messageForError(err));
      router.replace(verificationPage);
    });
  }, [router, token]);

  useEffect(() => {
    if (!token && !status.isFetching && (status.data?.status === 'verified' ||
      status.data?.status === 'signed_in')) rememberEmailWait(false);
  }, [status.data?.status, token]);

  useEffect(() => {
    if (!cooldown) return;
    const timeout = window.setTimeout(() => setCooldown(false), 30000);
    return () => window.clearTimeout(timeout);
  }, [cooldown]);

  const action = useMutation({
    mutationFn: async (operation: 'resend' | 'recover' | 'renew') => {
      setNotice('');
      setError('');
      if (operation === 'renew') {
        const data = await apiFetch<{
          verification_required?: boolean; verification_sent?: boolean;
        }>('/auth/register', {
          method: 'POST', body: { email: email.trim(), password, accept_terms: accept },
        });
        return { status: data.verification_required === false ? 'verified' :
          data.verification_sent === false ? 'undelivered' : 'renewed' };
      }
      return apiFetch<{ status: string }>('/auth/resend-verification', {
        method: 'POST', body: operation === 'recover' ? { email: email.trim(), password } : null,
      });
    },
    onSuccess: (data) => {
      setPassword('');
      setForm(null);
      setRenewNeeded(false);
      if (data.status === 'verified') {
        rememberEmailWait(false);
        setResult('verified');
      } else {
        rememberEmailWait(true);
        setResult('waiting');
        if (data.status === 'undelivered')
          setError('Reservasi tersedia, tapi email belum terkirim. Gunakan Kirim ulang tautan.');
        else
          setNotice('Tautan baru dikirim. Buka email Recaps yang terbaru.');
        if (data.status === 'sent') setCooldown(true);
      }
      void status.refetch();
    },
    onError: (err) => {
      const code = errorCodeOf(err);
      if (code === 'verification_expired') {
        setRenewNeeded(true);
        setForm('renew');
      } else if (code === 'invalid_credentials' && !form) {
        setForm('resend');
      } else if (code === 'verification_resend_cooldown') {
        setCooldown(true);
      }
      setError(messageForError(err));
      void status.refetch();
    },
  });

  const checkedStatus = !token && !status.isError && !status.isFetching ? status.data?.status : undefined;
  const signedIn = checkedStatus === 'signed_in';
  const verified = result === 'verified' || (!error && checkedStatus === 'verified');
  const outsideVerification = checkedStatus === 'unknown' && !pending && !error;
  const checking = (token && !error && result !== 'verified') ||
    (!token && status.isPending && !pending && !error);
  const heading = signedIn ? 'Akun sudah terverifikasi' : verified ? 'Email terverifikasi' :
    checking ? 'Memeriksa verifikasi' : outsideVerification ? 'Tautan verifikasi diperlukan' :
    'Cek email verifikasi';
  const expired = renewNeeded || (!token && status.data?.status === 'expired');
  const known = status.data?.status === 'waiting';
  const recovering = form !== null;
  return (
    <div className="step auth">
      <h1>{heading}</h1>
      {signedIn ? (
        <>
          <p className="auth-lead">Kamu sedang masuk dengan akun yang emailnya sudah terverifikasi.</p>
          <Link href="/app" className={btnPrimary}>Kembali ke ruang kerja</Link>
        </>
      ) : verified ? (
        <>
          <p className="auth-lead">Email kamu terverifikasi. Selamat datang di Recaps.</p>
          <Link href="/login?next=/onboarding" className={btnPrimary}>Masuk ke Recaps</Link>
        </>
      ) : checking ? <Spinner label="Memeriksa verifikasi…" /> : (
        <>
          <p className="auth-lead">
            {expired ? 'Reservasi kursimu sudah habis. Ajukan reservasi baru di halaman ini.'
              : 'Buka tautan terbaru dari Recaps di kotak masuk atau spam. Kalau tautan bermasalah, kamu bisa langsung meminta yang baru.'}
          </p>
          {error && <Alert kind="error">{error}</Alert>}
          {status.isError && !error && <Alert kind="error">Status akun belum bisa diperiksa. Coba lagi.</Alert>}
          {notice && <Alert kind="success">{notice}</Alert>}
          {recovering ? (
            <form className="auth-fields" onSubmit={(event) => {
              event.preventDefault();
              if (!action.isPending) action.mutate(form === 'renew' ? 'renew' : 'recover');
            }}>
              <Field id="wait-email" label="Email">
                <input id="wait-email" className={inputCls} type="email" autoComplete="email"
                  value={email} onChange={(event) => setEmail(event.target.value)} required />
              </Field>
              <Field id="wait-password" label="Kata sandi">
                <input id="wait-password" className={inputCls} type="password"
                  autoComplete={form === 'renew' ? 'new-password' : 'current-password'}
                  value={password} onChange={(event) => setPassword(event.target.value)}
                  minLength={10} maxLength={256} required />
              </Field>
              {form === 'renew' && (
                <label className="agreement">
                  <input type="checkbox" checked={accept} onChange={(event) => setAccept(event.target.checked)} required />
                  <span>Saya setuju dengan <Link href="/terms" target="_blank">Syarat Layanan</Link>{' '}
                    dan <Link href="/privacy" target="_blank">Kebijakan Privasi</Link>.</span>
                </label>
              )}
              <button type="submit" className={btnPrimary} disabled={action.isPending || (form === 'resend' && cooldown)}>
                {form === 'renew' ? 'Perbarui reservasi dan kirim email' : 'Kirim ulang tautan'}
              </button>
            </form>
          ) : (
            <div className="row flex-wrap">
              <button type="button" className={btnPrimary} disabled={action.isPending || status.isPending || (!expired && cooldown)}
                onClick={() => {
                  if (expired) setForm('renew');
                  else if (known) action.mutate('resend');
                  else setForm('resend');
                }}>
                {expired ? 'Perbarui reservasi' : cooldown ? 'Coba kirim ulang dalam 30 detik' : 'Kirim ulang tautan'}
              </button>
              {!expired && (
                <button type="button" className={btnSecondary} disabled={!!token || status.isFetching}
                  onClick={() => void status.refetch()}>
                  Cek status verifikasi
                </button>
              )}
            </div>
          )}
          {!known && !expired && form !== 'renew' && (
            <button type="button" className="text-action" onClick={() => setForm('renew')}>
              Perbarui reservasi jika sudah habis
            </button>
          )}
        </>
      )}
    </div>
  );
}

export default function EmailVerificationPage() {
  return <Entry pose="think"><Suspense fallback={<Spinner />}><EmailVerification /></Suspense></Entry>;
}
