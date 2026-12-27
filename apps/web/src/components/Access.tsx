'use client';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, ArrowUpRight } from 'lucide-react';
import { apiFetch, GOOGLE_LOGIN_URL } from '@/lib/api';

interface Options {
  registration_open: boolean;
  google: boolean;
  mail: boolean;
  billing: boolean;
  billing_live?: boolean;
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
