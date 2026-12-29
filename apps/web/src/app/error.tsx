'use client';
import Link from 'next/link';
import { useEffect } from 'react';
import { reportFailure } from '@/lib/report-failure';
import { Entry } from '@/components/chrome';
export default function ErrorPage({ reset }: { reset: () => void }) {
  useEffect(() => reportFailure('render'), []);
  return (
    <Entry pose="error">
      <h1>Halaman gagal dimuat</h1>
      <p role="alert" className="muted mb-6">
        Coba muat ulang atau periksa status layanan Recaps.
      </p>
      <div className="row">
        <button className="button primary" onClick={reset}>
          Coba lagi
        </button>
        <Link href="/app/private" className="button secondary">Buka catatan lokal</Link>
        <Link href="/status" className="button secondary">
          Status sistem
        </Link>
      </div>
    </Entry>
  );
}
