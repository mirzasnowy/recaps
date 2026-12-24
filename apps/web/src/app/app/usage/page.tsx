'use client';
import { RoomHeading } from '@/components/RoomHeading';

import React from 'react';
import { Check } from 'lucide-react';
import { PlanTickets } from '@/components/PlanTickets';
import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatBytes } from '@/lib/format';
import type { Usage } from '@/lib/types';
import { useOptions } from '@/components/Access';
import QuotaBanner from '@/components/QuotaBanner';
import { Alert, Badge, btnPrimary, ErrorState, ProgressBar, Skeleton } from '@/components/ui';

export default function UsagePage() {
  const options = useOptions();
  const usage = useQuery({
    queryKey: ['usage'],
    queryFn: () => apiFetch<Usage>('/usage'),
  });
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
  const activePlan = (
    <span className="active-plan">
      <Check aria-hidden="true" /> Paket aktif
    </span>
  );

  return (
    <div className="stack room usage-room">
      <RoomHeading room="usage" title="Pemakaian &amp; paket" description="Kuota bulanan diperbarui setiap tanggal 1 pukul 00.00 UTC." />
      {u ? <QuotaBanner usage={u} /> : null}
      {usage.isPending ? <Skeleton rows={4} /> : null}
      {usage.isError ? <ErrorState error={usage.error} onRetry={() => usage.refetch()} /> : null}

      {u ? (
        <section className="panel meters" aria-label="Pemakaian saat ini">
          <h2 className="spread">
            {Math.max(0, Math.round(u.minutes_limit - u.minutes_used))} menit tersisa
            <Badge tone="teal">{isPlus ? 'Plus (uji coba)' : 'Gratis'}</Badge>
          </h2>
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
        </section>
      ) : null}

      <section className="stack" aria-labelledby="plans-title">
        <h2 id="plans-title">Perbandingan paket</h2>
        <PlanTickets
          freeAction={u && !isPlus ? activePlan : <span>Tanpa biaya</span>}
          plusAction={
            isPlus ? (
              activePlan
            ) : !u || options.isPending ? null : options.data?.billing ? (
              <button type="button" className={btnPrimary} onClick={upgrade} disabled={busy}>
                {busy ? 'Membuka pembayaran…' : 'Coba Plus (sandbox)'}
              </button>
            ) : options.isError ? (
              <button className="text-action" onClick={() => options.refetch()}>
                Cek lagi akses Plus
              </button>
            ) : (
              <span>Plus belum tersedia di server ini</span>
            )
          }
        />
        {error ? <Alert kind="error">{error}</Alert> : null}
        <p className="muted text-sm">
          Plus masih dalam tahap uji coba. Harga bisa berubah dan tidak ada tagihan nyata.
        </p>
      </section>
    </div>
  );
}
