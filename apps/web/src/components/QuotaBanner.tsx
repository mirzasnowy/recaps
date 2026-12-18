'use client';

import Link from 'next/link';
import type { Usage } from '@/lib/types';
import { Alert } from './ui';

export default function QuotaBanner({ usage }: { usage: Usage }) {
  const pct = usage.minutes_limit > 0 ? (usage.minutes_used / usage.minutes_limit) * 100 : 0;
  if (pct >= 100) {
    return (
      <Alert kind="error">
        Kuota bulan ini habis. Kuota direset tanggal 1.{' '}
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
