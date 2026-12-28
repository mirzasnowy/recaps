'use client';

import Link from 'next/link';
import type { Usage } from '@/lib/types';
import { Alert } from './ui';

export default function QuotaBanner({ usage }: { usage: Usage }) {
  const pct = usage.minutes_limit > 0 ? (usage.minutes_used / usage.minutes_limit) * 100 : 0;
  if(usage.verification_required) return <Alert kind="warn">Verifikasi email untuk memakai AI Recaps. Kamu bisa tetap merekam di perangkat ini.</Alert>;
  if (pct >= 100) {
    return (
      <Alert kind="error">
        Menit transkripsi Recaps habis. <Link href="/app/private" className="underline">Lanjutkan di Mode Privat</Link> atau{' '}
        <Link href="/app/usage" className="font-medium underline underline-offset-2">Lihat paket Plus</Link>.
      </Alert>
    );
  }
  if (pct >= 80) {
    return (
      <Alert kind="warn">
        Kuota menitmu hampir habis ({Math.round(usage.minutes_used)} dari {usage.minutes_limit}).{' '}
        <Link href="/app/usage" className="font-medium underline underline-offset-2">Lihat paket Plus</Link>
      </Alert>
    );
  }
  return null;
}
