'use client';
import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'next/navigation';
import { ArrowUpRight } from 'lucide-react';
import { apiFetch, currentUser, GOOGLE_LOGIN_URL } from '@/lib/api';
import { errorCodeOf, isUnauthorized, messageForError } from '@/lib/errors';
import { Friend } from './Cast';
import { Alert } from './ui';

interface Options {
  google: boolean;
  mail: boolean;
  billing: boolean;
  preview: boolean;
  sample_audio: boolean;
  extractive: boolean;
}
export function useOptions() {
  return useQuery({
    queryKey: ['options'],
    queryFn: () => apiFetch<Options>('/auth/options'),
    retry: false,
    staleTime: 300000,
  });
}

export function SignInChoices({ registration = false }: { registration?: boolean }) {
  const options = useOptions();
  const router = useRouter();
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const demo = options.data?.preview && !registration;
  const session = useQuery({
    queryKey: ['preview-session'],
    enabled: !!demo,
    retry: false,
    staleTime: 0,
    refetchOnWindowFocus: true,
    queryFn: async () => {
      try {
        return await currentUser();
      } catch (error) {
        if (isUnauthorized(error)) return null;
        throw error;
      }
    },
  });
  const sample = session.data?.email.endsWith('@recaps.invalid');
  if (!options.data?.google && !demo) return null;
  async function openSample(signOut = false) {
    if (busy) return;
    setError('');
    setBusy(true);
    try {
      if (signOut) {
        await apiFetch('/auth/logout', { method: 'POST', body: {} });
      }
      if (!session.data || signOut) {
        await apiFetch('/preview/session', { method: 'POST', body: {} });
      }
      qc.clear();
      router.replace('/app');
    } catch (e) {
      if (errorCodeOf(e) === 'session_active') {
        await session.refetch();
      } else {
        if (signOut) qc.clear();
        setError(messageForError(e));
      }
      setBusy(false);
    }
  }
  return (
    <div className="access-options">
      {options.data?.google && (
        <a href={GOOGLE_LOGIN_URL} className="button secondary w-full">
          Lanjutkan dengan Google
        </a>
      )}
      {demo && (
        <button
          type="button"
          className="sample-entry"
          onClick={() => openSample()}
          disabled={busy || session.isPending}
        >
          <Friend index={1} size={43} />
          <span>
            <strong>
              {busy
                ? 'Membuka ruang…'
                : sample
                  ? 'Lanjutkan ruang contoh'
                  : session.data
                    ? 'Buka ruang saya'
                    : 'Coba ruang contoh'}
            </strong>
            <small>
              {session.data ? 'Sesi aktif di perangkat ini' : '3 rapat dan 1 dokumen lokal'}
            </small>
          </span>
          <ArrowUpRight size={19} />
        </button>
      )}
      {demo && session.data && !sample && (
        <button
          type="button"
          className="text-action"
          disabled={busy}
          onClick={() => openSample(true)}
        >
          Keluar dan coba ruang contoh
        </button>
      )}
      {error && <Alert kind="error">{error}</Alert>}
    </div>
  );
}
