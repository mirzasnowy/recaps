'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { Alert, btnPrimary, btnSecondary, Field, inputCls } from '@/components/ui';

type Status = { saved: boolean; connected: boolean; last_four: string | null; model: string };
const endpoint = '/settings/groq';

export function AccountGroq({ userId }: { userId: string }) {
  const query = useQueryClient();
  const cache = ['account-groq', userId];
  const [key, setKey] = useState('');
  const status = useQuery({ queryKey: cache, queryFn: () => apiFetch<Status>(endpoint) });
  const action = useMutation({
    mutationFn: (kind: 'save' | 'test' | 'remove') => {
      if (kind === 'save') return apiFetch<Status>(endpoint, { method: 'PUT', body: { key } });
      if (kind === 'test') return apiFetch<Status>(endpoint + '/test', { method: 'POST' });
      return apiFetch<Status>(endpoint, { method: 'DELETE' });
    },
    onSuccess: (result) => {
      query.setQueryData(cache, result);
      setKey('');
    },
    onError: () => { void query.invalidateQueries({ queryKey: cache }); },
  });
  const data = status.data;
  return (
    <section className="panel stack">
      <h2>Groq untuk rapat cloud</h2>
      <p className="hint">Saat kunci disimpan, Recaps mengirim konteks rapat atau referensi ke Groq untuk ringkasan, tugas, dan Q&A cloud. Pemakaian mengikuti akun Groq milikmu.</p>
      {status.isPending && <p role="status">Memuat status Groq…</p>}
      {status.isError && <Alert kind="error">{messageForError(status.error)}</Alert>}
      {data && (
        <p role="status">
          {data.connected ? 'Groq terhubung' : data.saved ? 'Kunci tersimpan. Tes koneksi untuk memeriksanya.' : 'Groq belum tersambung'}
          {data.last_four && <> · •••• {data.last_four} · {data.model}</>}
        </p>
      )}
      {action.error && <Alert kind="error">{messageForError(action.error)}</Alert>}
      <form onSubmit={(e) => { e.preventDefault(); action.mutate('save'); }} className="stack">
        <Field id="groq-key" label={data?.saved ? 'Kunci Groq pengganti' : 'Kunci API Groq'}>
          <input id="groq-key" type="password" autoComplete="off" className={inputCls}
            value={key} maxLength={204} onChange={(e) => setKey(e.target.value)} />
        </Field>
        <div className="row flex-wrap">
          <button className={btnPrimary} disabled={!key.trim() || action.isPending}>
            {data?.saved ? 'Ganti kunci' : 'Simpan kunci'}
          </button>
          {data?.saved && <>
            <button type="button" className={btnSecondary} disabled={action.isPending}
              onClick={() => action.mutate('test')}>Tes koneksi</button>
            <button type="button" className={btnSecondary} disabled={action.isPending}
              onClick={() => action.mutate('remove')}>Hapus kunci</button>
          </>}
        </div>
      </form>
    </section>
  );
}
