'use client';

import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { API_BASE } from '@/lib/api';
import { PublicFooter, PublicHeader } from '@/components/chrome';
import { Badge, btnSecondary, cardCls, Spinner } from '@/components/ui';

interface Check { name: string; ok: boolean; detail: string }

async function check(path: string, name: string): Promise<Check> {
  const started = performance.now();
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    const res = await fetch(`${API_BASE}${path}`, { signal: ctrl.signal, cache: 'no-store' });
    clearTimeout(timer);
    const ms = Math.round(performance.now() - started);
    return { name, ok: res.ok, detail: res.ok ? `OK · ${ms} ms` : `HTTP ${res.status} · ${ms} ms` };
  } catch {
    return { name, ok: false, detail: 'Tidak terjangkau dari browsermu' };
  }
}

export default function StatusPage() {
  const q = useQuery({
    queryKey: ['status'],
    queryFn: async () => {
      const [health, ready] = await Promise.all([
        check('/healthz', 'API (healthz)'),
        check('/readyz', 'Kesiapan layanan (readyz: database & antrean)'),
      ]);
      return { checks: [health, ready], at: new Date() };
    },
    refetchInterval: 60_000,
  });

  const checks = q.data?.checks || [];
  const allOk = checks.length > 0 && checks.every((c) => c.ok);
  const someOk = checks.some((c) => c.ok);
  const overall = q.isPending ? 'Memeriksa…' : allOk ? 'Operasional' : someOk ? 'Gangguan sebagian' : 'Gangguan';

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-12 sm:px-6">
        <h1 className="text-3xl font-bold">Status</h1>
        <div className={`${cardCls} mt-6`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="flex items-center gap-3 text-lg font-semibold">
              <span aria-hidden className={`inline-block h-3 w-3 rounded-full ${q.isPending ? 'bg-zinc-400' : allOk ? 'bg-emerald-600' : someOk ? 'bg-amber-500' : 'bg-red-600'}`} />
              {overall}
            </p>
            <button type="button" className={btnSecondary} onClick={() => q.refetch()} disabled={q.isFetching}>
              {q.isFetching ? 'Memeriksa…' : 'Periksa lagi'}
            </button>
          </div>
          {q.isPending ? <Spinner label="Memeriksa layanan…" /> : null}
          {q.isError ? (
            <p role="alert" className="mt-4 text-sm text-red-700 dark:text-red-300">
              Pemeriksaan status gagal. Coba lagi sebentar lagi.
            </p>
          ) : null}
          {checks.length > 0 ? (
            <ul className="mt-5 divide-y divide-zinc-100 dark:divide-zinc-800">
              {checks.map((c) => (
                <li key={c.name} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                  <span>{c.name}</span>
                  <span className="flex items-center gap-2">
                    <span className="text-zinc-500">{c.detail}</span>
                    <Badge tone={c.ok ? 'teal' : 'red'}>{c.ok ? 'Operasional' : 'Gangguan'}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          ) : null}
          {q.data ? (
            <p className="mt-4 text-xs text-zinc-500">
              Terakhir diperiksa{' '}
              {new Intl.DateTimeFormat('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(q.data.at)}{' '}
              dari browsermu. Pemeriksaan otomatis tiap menit.
            </p>
          ) : null}
        </div>

        <section className="mt-10">
          <h2 className="text-xl font-semibold">Riwayat insiden</h2>
          <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-300">
            Belum ada insiden yang tercatat. Bila nanti ada gangguan nyata, post-mortem singkatnya
            akan ditulis di sini — apa yang terjadi, dampaknya, dan perbaikannya.
          </p>
        </section>
      </main>
      <PublicFooter />
    </div>
  );
}
