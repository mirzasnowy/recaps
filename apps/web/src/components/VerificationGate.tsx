'use client';

import { useEffect, type ReactNode } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { useWaitingForEmail, verificationPage } from '@/lib/email-verification';
import { Spinner } from './ui';

export function VerificationGate({ children }: { children: ReactNode }) {
  const waiting = useWaitingForEmail();
  const router = useRouter();
  const path = usePathname();
  // Register consumes old email links and directs them to the verification page.
  const blocked = waiting && ![verificationPage, '/register', '/terms', '/privacy'].includes(path);
  useEffect(() => {
    if (blocked) router.replace(verificationPage);
  }, [blocked, router]);
  return blocked ? <Spinner label="Membuka halaman verifikasi email…" /> : children;
}
