'use client';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, ArrowUpRight } from 'lucide-react';
import { apiFetch, GOOGLE_LOGIN_URL } from '@/lib/api';

export interface PlanLimits {
  minutes_per_month: number;
  max_meeting_minutes: number;
  asks_per_day: number;
  max_docs: number;
  max_kb_bytes: number;
  live_sessions?: number;
}

interface Options {
  registration_open: boolean;
  registration_limit: number;
  registration_remaining: number | null;
  registration_release_ms?: number | null;
  google: boolean;
  mail: boolean;
  billing: boolean;
  billing_live?: boolean;
  plans?: Record<'free' | 'plus', PlanLimits>;
  preview: boolean;
  sample_audio: boolean;
  extractive: boolean;
  max_upload_bytes?: number;
}
export function useOptions(refreshSeats = false) {
  return useQuery({
    queryKey: ['options'],
    queryFn: () => apiFetch<Options>('/auth/options'),
    retry: false,
    staleTime: refreshSeats ? 0 : 300000,
    refetchInterval: (query) => {
      if (!refreshSeats) return false;
      const release = query.state.data?.registration_release_ms;
      return release == null ? 15000 : Math.max(250, Math.min(15000, release + 75));
    },
    refetchOnWindowFocus: refreshSeats,
    refetchOnReconnect: refreshSeats,
  });
}

export function RegistrationAction() {
  const options = useOptions();
  const open = options.isSuccess && options.data.registration_open === true;
  return (
    <Link href={open ? '/register' : '/login'} className="button primary">
      {open ? 'Buat akun gratis' : 'Masuk ke akun'} <ArrowRight />
    </Link>
  );
}

export function SignInChoices({ registration = false }: { registration?: boolean }) {
  const options = useOptions();
  if (registration && !options.data?.google) return null;
  return (
    <div className="access-options">
      {options.data?.google && (
        <a href={GOOGLE_LOGIN_URL} className="button secondary w-full">
          Lanjutkan dengan Google
        </a>
      )}
      {!registration && (
        <Link href="/app" className="local-entry">
          <span>
            <strong>Lanjutkan tanpa akun</strong>
            <small>Rekaman dan catatan disimpan di browser ini.</small>
          </span>
          <ArrowUpRight size={19} aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}
