'use client';

import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatBytes } from '@/lib/format';
import type { Usage } from '@/lib/types';
import QuotaBanner from '@/components/QuotaBanner';
import { Alert, Badge, btnPrimary, cardCls, ErrorState, ProgressBar, Skeleton } from '@/components/ui';

const PLAN_ROWS: [string, string, string][] = [
  ['Menit transkripsi per bulan', '300', '1.500'],
  ['Panjang rapat maksimum', '90 menit', '3 jam'],
  ['Knowledge base', '20 dokumen / 50 MB', '200 dokumen / 1 GB'],
  ['Pertanyaan AI per hari', '50', '500'],
  ['Real-time', 'Ya, 1 sesi sekaligus', 'Ya, 3 sesi sekaligus'],
  ['Retensi audio', 'Maks 30 hari', 'Maks 1 tahun'],
];

export default function UsagePage() {
  const usage = useQuery({ queryKey: ['usage'], queryFn: () => apiFetch<Usage>('/usage') });
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function upgrade() {
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<{ url: string }>('/billing/checkout', { method: 'POST', body: {} });
      if (r.url) window.location.href = r.url;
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
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Pemakaian & paket</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
          Kuota bulanan memakai kalender UTC dan direset tanggal 1. Paket Plus berjalan dalam
          mode sandbox — latihan engineering, tidak menagih uang asli.
        </p>
      </div>

      {u ? <QuotaBanner usage={u} /> : null}
      {error ? <Alert kind="error">{error}</Alert> : null}
      {usage.isPending ? <Skeleton rows={4} /> : null}
      {usage.isError ? <ErrorState error={usage.error} onRetry={() => usage.refetch()} /> : null}

      {u ? (
        <section className={`${cardCls} space-y-5`} aria-label="Pemakaian saat ini">
          <h2 className="flex items-center gap-2 font-semibold">
            Paketmu: {isPlus ? 'Plus (sandbox)' : 'Gratis'}
            <Badge tone={isPlus ? 'teal' : 'zinc'}>{isPlus ? 'Plus' : 'Gratis'}</Badge>
          </h2>
          <ProgressBar pct={u.minutes_limit ? (u.minutes_used / u.minutes_limit) * 100 : 0}
            label={`Menit transkripsi: ${Math.round(u.minutes_used)} dari ${u.minutes_limit} menit`} />
          <ProgressBar pct={u.asks_limit ? (u.asks_today / u.asks_limit) * 100 : 0}
            label={`Pertanyaan AI hari ini: ${u.asks_today} dari ${u.asks_limit}`} />
          <ProgressBar pct={u.docs_limit ? (u.docs_count / u.docs_limit) * 100 : 0}
            label={`Dokumen knowledge base: ${u.docs_count} dari ${u.docs_limit}`} />
          <ProgressBar pct={u.kb_bytes_limit ? (u.kb_bytes / u.kb_bytes_limit) * 100 : 0}
            label={`Ukuran knowledge base: ${formatBytes(u.kb_bytes)} dari ${formatBytes(u.kb_bytes_limit)}`} />
          {!isPlus ? (
            <div>
              <button type="button" className={btnPrimary} onClick={upgrade} disabled={busy}>
                {busy ? 'Membuka pembayaran sandbox…' : 'Upgrade ke Plus (sandbox)'}
              </button>
              <p className="mt-2 text-xs text-zinc-500">
                Pembayaran memakai mode uji (sandbox). Tidak ada uang asli yang ditagih.
              </p>
            </div>
          ) : (
            <p className="text-sm text-zinc-600 dark:text-zinc-300">
              Kamu sudah di paket Plus (sandbox). Terima kasih sudah mencoba.
            </p>
          )}
        </section>
      ) : null}

      <section className={cardCls} aria-label="Perbandingan paket">
        <h2 className="font-semibold">Gratis vs Plus</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-zinc-200 text-left dark:border-zinc-700">
                <th scope="col" className="py-2 pr-4 font-medium">Fitur</th>
                <th scope="col" className="py-2 pr-4 font-medium">Gratis</th>
                <th scope="col" className="py-2 font-medium">Plus (sandbox)</th>
              </tr>
            </thead>
            <tbody>
              {PLAN_ROWS.map(([feature, free, plus]) => (
                <tr key={feature} className="border-b border-zinc-100 dark:border-zinc-800">
                  <th scope="row" className="py-2.5 pr-4 text-left font-normal">{feature}</th>
                  <td className="py-2.5 pr-4">{free}</td>
                  <td className="py-2.5">{plus}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-zinc-600 dark:text-zinc-300">
          <li>Pada 80% kuota, banner peringatan tampil di dashboard.</li>
          <li>Pada 100%, rekaman baru ditolak: “Kuota bulan ini habis. Kuota direset tanggal 1. Lihat paket Plus.”</li>
          <li>Rapat yang sedang berjalan tidak dipotong mendadak; ada peringatan 5 menit sebelum batas.</li>
        </ul>
      </section>
    </div>
  );
}
