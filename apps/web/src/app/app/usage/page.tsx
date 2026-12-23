'use client';

import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatBytes } from '@/lib/format';
import type { Usage } from '@/lib/types';
import { useOptions } from '@/components/Access';
import QuotaBanner from '@/components/QuotaBanner';
import { Alert, Badge, btnPrimary, cardCls, ErrorState, ProgressBar, Skeleton } from '@/components/ui';

const PLAN_ROWS: [string, string, string][] = [
  ['Menit transkripsi per bulan', '300', '1.500'],
  ['Panjang rapat maksimum', '90 menit', '3 jam'],
  ['Knowledge base', '20 dokumen / 50 MB', '200 dokumen / 1 GB'],
  ['Pertanyaan AI per hari', '50', '500'],
  ['Real-time', 'Ya, 1 sesi sekaligus', 'Ya, 3 sesi sekaligus'],
];

export default function UsagePage() {
  const options = useOptions();
  const usage = useQuery({ queryKey: ['usage'], queryFn: () => apiFetch<Usage>('/usage') });
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function upgrade() {
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<{ checkout_url: string }>('/billing/checkout', {
        method: 'POST',
        body: {},
      });
      if (r.checkout_url && new URL(r.checkout_url).origin === 'https://checkout.stripe.com')
        window.location.href = r.checkout_url;
      else setError('Server tidak mengembalikan alamat pembayaran sandbox.');
    } catch (err) {
      setError(messageForError(err));
    } finally {
      setBusy(false);
    }
  }

  const u = usage.data;
  const isPlus = u?.plan === 'plus';

  return (
    <div className="stack room narrow">
      <div>
        <h1>Pemakaian &amp; paket</h1>
        <p className="muted mt-2">Kuota bulanan diperbarui setiap tanggal 1 pukul 00.00 UTC.</p>
      </div>
      {u ? <QuotaBanner usage={u} /> : null}
      {error ? <Alert kind="error">{error}</Alert> : null}
      {usage.isPending ? <Skeleton rows={4} /> : null}
      {usage.isError ? <ErrorState error={usage.error} onRetry={() => usage.refetch()} /> : null}

      {u ? (
        <section className={cardCls + ' meters'} aria-label="Pemakaian saat ini">
          <div className="allowance">
            <div className="gauge">
              <svg viewBox="0 0 100 100" aria-hidden>
                <circle cx="50" cy="50" r="43" />
                <circle
                  cx="50"
                  cy="50"
                  r="43"
                  pathLength={100}
                  strokeDasharray={
                    Math.max(0, Math.min(100, 100 - (u.minutes_used / (u.minutes_limit || 1)) * 100)) + ' 100'
                  }
                />
              </svg>
              <div>
                <strong>{Math.max(0, Math.round(u.minutes_limit - u.minutes_used))}</strong>
                <span>menit tersisa</span>
              </div>
            </div>
            <h2 className="spread">
              Kuota saya <Badge tone="teal">{isPlus ? 'Plus (uji coba)' : 'Gratis'}</Badge>
            </h2>
          </div>
          <ProgressBar
            pct={u.minutes_limit ? (u.minutes_used / u.minutes_limit) * 100 : 0}
            label={`Menit transkripsi: ${Math.round(u.minutes_used)} dari ${u.minutes_limit} menit`}
          />
          <ProgressBar
            pct={u.asks_limit ? (u.asks_today / u.asks_limit) * 100 : 0}
            label={`Pertanyaan AI hari ini: ${u.asks_today} dari ${u.asks_limit}`}
          />
          <ProgressBar
            pct={u.docs_limit ? (u.docs_count / u.docs_limit) * 100 : 0}
            label={`Dokumen referensi: ${u.docs_count} dari ${u.docs_limit}`}
          />
          <ProgressBar
            pct={u.kb_bytes_limit ? (u.kb_bytes / u.kb_bytes_limit) * 100 : 0}
            label={`Ukuran referensi: ${formatBytes(u.kb_bytes)} dari ${formatBytes(u.kb_bytes_limit)}`}
          />
          {!isPlus && !options.data?.billing ? (
            <p className="billing-actions muted">
              Paket Gratis aktif. Pembayaran Plus belum tersedia di server ini.
            </p>
          ) : !isPlus ? (
            <div className="billing-actions">
              <button type="button" className={btnPrimary} onClick={upgrade} disabled={busy}>
                {busy ? 'Membuka pembayaran sandbox…' : 'Upgrade ke Plus (sandbox)'}
              </button>
              <p className="mt-2 text-xs text-zinc-500">
                Pembayaran memakai mode uji (sandbox). Tidak ada uang asli yang ditagih.
              </p>
            </div>
          ) : (
            <p className="billing-actions muted">
              Kamu sudah di paket Plus (sandbox). Terima kasih sudah mencoba.
            </p>
          )}
        </section>
      ) : null}

      <section className={cardCls + ' compare'}>
        <h2>Perbandingan paket</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-zinc-200 text-left dark:border-zinc-700">
                <th scope="col" className="py-2 pr-4 font-medium">
                  Fitur
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Gratis
                </th>
                <th scope="col" className="py-2 font-medium">
                  Plus (sandbox)
                </th>
              </tr>
            </thead>
            <tbody>
              {PLAN_ROWS.map(([feature, free, plus]) => (
                <tr key={feature} className="border-b border-zinc-100 dark:border-zinc-800">
                  <th scope="row" className="py-2.5 pr-4 text-left font-normal">
                    {feature}
                  </th>
                  <td className="py-2.5 pr-4">{free}</td>
                  <td className="py-2.5">{plus}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="hint mt-5">Pembayaran Plus masih dalam mode uji. Tidak ada biaya yang ditagihkan.</p>
      </section>
    </div>
  );
}
