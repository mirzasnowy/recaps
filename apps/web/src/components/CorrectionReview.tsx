'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, type ApiOptions } from '@/lib/api';
import { ApiError, messageForError } from '@/lib/errors';
import { formatMs } from '@/lib/format';
import { btnPrimary, btnSecondary, cardCls, inputCls } from '@/components/ui';

type Suggestion = {
  id: number; start_ms: number; before: string; proposed: string; confirmed?: string;
  confidence: number; state: string; reason: string;
};
type Term = { id: string; heard: string; preferred: string };

export default function CorrectionReview({ id }: { id: string }) {
  const qc = useQueryClient();
  const url = '/meetings/' + id + '/corrections';
  const [edit, setEdit] = useState<{ id: number; text: string }>();
  const [confirm, setConfirm] = useState('');
  const review = useQuery({
    queryKey: ['corrections', id], gcTime: 0, retry: false,
    queryFn: () => apiFetch<{ version: number; items: Suggestion[] }>(url),
  });
  const terms = useQuery({
    queryKey: ['glossary', id], gcTime: 0, retry: false,
    queryFn: () => apiFetch<{ items: Term[] }>('/glossary'),
  });
  const action = useMutation({
    mutationFn: ({ path, ...opts }: ApiOptions & { path: string }) => apiFetch(path, opts),
    onSettled: async () => {
      setConfirm('');
      setEdit(undefined);
      await Promise.all(['transcript', 'corrections', 'glossary', 'summary'].map(
        key => qc.invalidateQueries({ queryKey: [key, id] })
      ));
    },
  });
  const error = action.error || review.error || terms.error;
  if (error instanceof ApiError && error.status === 403) return null;
  const items = review.data?.items ?? [];
  const pending = items.filter(item => item.state === 'pending');
  const high = pending.filter(item => item.confidence >= 90).map(item => item.id);
  const stamp = JSON.stringify([review.data?.version, high]);
  function decide(ids: number[], decision: string, text?: string) {
    action.mutate({ path: url + '/review', method: 'POST',
      body: { ids, decision, text, version: review.data?.version } });
  }
  return (
    <details className={cardCls + ' my-3 no-print'}>
      <summary className="cursor-pointer font-medium">Tinjau koreksi Plus ({pending.length})</summary>
      <p className="my-3 text-sm">Glosarium pribadi disimpan di akun Cloud. Pencocokan tanpa AI eksternal.
        Setelah Anda menyetujui perubahan, ringkasan dan tugas dihitung ulang. Riwayat tersedia di ekspor akun.</p>
      {error && <p role="alert">{messageForError(error)}</p>}
      <fieldset disabled={action.isPending} className="grid gap-3">
        <form className="flex flex-wrap items-end gap-2" onSubmit={e => {
          e.preventDefault();
          const form = e.currentTarget;
          action.mutate({ path: '/glossary', method: 'POST', body: Object.fromEntries(new FormData(form)) },
            { onSuccess: () => form.reset() });
        }}>
          <label>Terdengar sebagai<input required minLength={2} maxLength={80} name="heard" className={inputCls} /></label>
          <label>Ejaan pilihan<input required minLength={2} maxLength={80} name="preferred" className={inputCls} /></label>
          <label>Jenis<select name="kind" className={inputCls}>
            <option value="other">Lainnya</option><option value="technical">Teknis</option>
            <option value="name">Nama</option><option value="number">Angka</option><option value="date">Tanggal</option>
          </select></label>
          <button className={btnSecondary}>Simpan istilah</button>
        </form>
        {terms.data?.items.map(t => <div key={t.id}>{t.heard} → {t.preferred}{' '}
          <button className={btnSecondary} onClick={() => action.mutate({
            path: '/glossary/' + t.id, method: 'DELETE',
          })}>Hapus istilah</button></div>)}
        <button className={btnPrimary} disabled={!terms.data?.items.length}
          onClick={() => action.mutate({ path: url, method: 'POST' })}>Cari usulan</button>
        {!pending.length && review.isSuccess && <p role="status">Tidak ada usulan menunggu.</p>}
        {pending.map(c => <article key={c.id} className="grid gap-2 border-t py-3">
          <p>{formatMs(c.start_ms)} · {c.reason} · Keyakinan {c.confidence >= 90 ? 'tinggi' : 'perlu diperiksa'}</p>
          <del>{c.before}</del><ins>{c.proposed}</ins>
          <div className="flex flex-wrap gap-2">
            <button className={btnPrimary} onClick={() => decide([c.id], 'accept')}>Terima</button>
            <button className={btnSecondary} onClick={() => decide([c.id], 'reject')}>Tolak</button>
            <button className={btnSecondary} onClick={() => setEdit({ id: c.id, text: c.proposed })}>Edit usulan</button>
          </div>
          {edit?.id === c.id && <>
            <textarea aria-label="Revisi usulan" className={inputCls} maxLength={4000} value={edit.text}
              onChange={e => setEdit({ id: c.id, text: e.target.value })} />
            <button className={btnPrimary} disabled={!edit.text.trim()}
              onClick={() => decide([c.id], 'edit', edit.text)}>Terapkan revisi</button>
          </>}
        </article>)}
        {high.length > 1 && <>
          <label><input type="checkbox" checked={stamp === confirm}
            onChange={e => setConfirm(e.target.checked ? stamp : '')} /> Saya sudah memeriksa semua usulan berkeyakinan tinggi</label>
          <button disabled={stamp !== confirm} className={btnPrimary}
            onClick={() => decide(high, 'accept')}>Terima {high.length} usulan berkeyakinan tinggi</button>
        </>}
        {items.filter(c => c.confirmed).map(c => <div key={c.id}>
          {formatMs(c.start_ms)} · Sebelumnya <del>{c.before}</del> → {c.confirmed}
        </div>)}
      </fieldset>
    </details>
  );
}
