'use client';

import React from 'react';
import { Friend } from '@/components/Cast';
import { useQuery } from '@tanstack/react-query';
import { API_BASE, currentUser } from '@/lib/api';
import { useTextConnection } from '@/lib/account-ai';
import { PublicFooter, PublicHeader } from '@/components/chrome';
import { Badge, btnSecondary, Spinner } from '@/components/ui';

interface Check {
  name: string;
  ok: boolean;
  detail: string;
}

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
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser, retry: false });
  const { cloud, connection, selection, checking, missing, label: provider } = useTextConnection(me.data?.id);
  const q = useQuery({
    queryKey: ['status'],
    queryFn: async () => {
      const [health, ready] = await Promise.all([
        check('/healthz', 'Koneksi API'),
        check('/readyz', 'Basis data dan antrean'),
      ]);
      return { checks: [health, ready], at: new Date() };
    },
    refetchInterval: 60_000,
  });

  const checks = q.data?.checks || [];
  const allOk = checks.length > 0 && checks.every((c) => c.ok);
  const someOk = checks.some((c) => c.ok);
  const overall = q.isPending
    ? 'Memeriksa…'
    : allOk
      ? 'Operasional'
      : someOk
        ? 'Gangguan sebagian'
        : 'Tidak terjangkau';

  return (
    <>
      <PublicHeader />
      <main id="konten" tabIndex={-1} className="reading narrow">
        <div className="status-art">
          <Friend index={1} size={108} />
          <h1>Status sistem</h1>
        </div>
        <div className="panel mt-8 stack">
          <div className="spread">
            <h2 role="status">{overall}</h2>
            <button className={btnSecondary} disabled={q.isFetching} onClick={() => q.refetch()}>
              {q.isFetching ? 'Memeriksa…' : 'Periksa lagi'}
            </button>
          </div>
          {q.isPending && <Spinner />}
          {checks.map((c) => (
            <div className="spread status-line" key={c.name}>
              <div>
                <strong>{c.name}</strong>
                <p className="hint">{c.detail}</p>
              </div>
              <Badge tone={c.ok ? 'teal' : 'red'}>{c.ok ? 'Operasional' : 'Periksa koneksi'}</Badge>
            </div>
          ))}
          <div className="spread status-line">
            <div>
              <strong>Model bahasa (AI)</strong>
              <p className="hint">{selection
                ? (provider || 'Penyedia akun') + ' · ' + selection.model
                : !me.data ? 'Masuk untuk melihat koneksi AI akunmu.'
                  : missing ? 'Kunci tidak tersedia di browser ini.'
                  : checking ? 'Memuat koneksi AI akun…'
                    : cloud.isError ? 'Status akun tidak dapat dimuat.'
                      : 'Belum ada koneksi model bahasa untuk akun ini.'}</p>
            </div>
            <Badge tone={connection?.connected ? 'teal' : 'zinc'}>
              {connection?.connected ? 'Tes terakhir berhasil' : missing ? 'Kunci diperlukan' : selection ? 'Model tersimpan' : 'Belum terhubung'}
            </Badge>
          </div>
          {q.data && (
            <p className="hint">
              Diperiksa dari browser ini pada {q.data.at.toLocaleTimeString('id-ID')}. Diperbarui setiap
              menit.
            </p>
          )}
        </div>
      </main>
      <PublicFooter />
    </>
  );
}
