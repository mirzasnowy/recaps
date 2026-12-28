'use client';

import { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  aiSettings, encryptBrowserKey, getBrowserKey, getEncryptedKey, setEncryptedKey,
  useAiSettings, type AiSettings, type Connection,
} from '@/lib/account-ai';
import { apiFetch } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { Alert, btnPrimary, btnSecondary, Field, inputCls } from './ui';

export default function AccountAI({ userId }: { userId: string }) {
  const state = useAiSettings(userId);
  if (state.isError) return <Alert kind="error">{messageForError(state.error)}</Alert>;
  if (!state.data) return <p role="status">Memuat pengaturan model bahasa…</p>;
  return <Editor userId={userId} initial={state.data} />;
}

function Editor({ userId, initial }: { userId: string; initial: AiSettings }) {
  const cache = useQueryClient();
  const queryKey = ['account-ai', userId];
  const state = useAiSettings(userId);
  const current = state.data?.connection;
  const [provider, setProvider] = useState(initial.connection?.provider || initial.providers[0]?.id || '');
  const [model, setModel] = useState(initial.connection?.model || initial.providers[0]?.default_model || '');
  const [storage, setStorage] = useState<Connection['storage']>(initial.connection?.storage || 'browser');
  const [key, setKey] = useState('');
  const label = initial.providers.find((p) => p.id === provider)?.label || 'penyedia';
  const currentLabel = initial.providers.find((p) => p.id === current?.provider)?.label;
  const [localKey, setLocalKey] = useState<boolean | null>(null);
  const location = current?.storage;
  const ending = current?.last_four;
  useEffect(() => {
    let alive = true;
    if (location === 'browser') {
      void getBrowserKey(userId).then((value) => {
        if (alive) setLocalKey(!!value && value.slice(-4) === ending);
      }).catch(() => { if (alive) setLocalKey(false); });
    }
    return () => { alive = false; };
  }, [userId, location, ending]);
  const changed = !current || current.provider !== provider || current.storage !== storage || current.model !== model.trim();
  const localMissing = current?.storage === 'browser' && localKey === false;
  const needsKey = !current || current.provider !== provider || current.storage !== storage || localMissing;
  const action = useMutation({
    mutationFn: async (operation: 'save' | 'test' | 'remove') => {
      if (operation === 'test') {
        const aiKey = current?.storage === 'browser' ? await getBrowserKey(userId) : undefined;
        if (current?.storage === 'browser' && !aiKey) throw new Error('Kunci belum tersimpan di browser ini.');
        return apiFetch<AiSettings>(aiSettings + '/test', { method: 'POST', aiKey });
      }
      if (operation === 'remove') {
        const result = await apiFetch<AiSettings>(aiSettings, { method: 'DELETE' });
        await setEncryptedKey(userId).catch(() => {});
        return result;
      }
      const value = key.trim();
      const draft = { provider, model: model.trim(), storage };
      if (storage === 'server') {
        const result = await apiFetch<AiSettings>(aiSettings, {
          method: 'PUT', body: { ...draft, ...(value && { key: value }) },
        });
        await setEncryptedKey(userId).catch(() => {});
        return result;
      }
      const previous = await getEncryptedKey(userId);
      const localKey = value || await getBrowserKey(userId);
      if (!localKey || !/^[!-~]{4,512}$/.test(localKey)) throw new Error('Masukkan kunci API yang valid.');
      if (value) await setEncryptedKey(userId, await encryptBrowserKey(userId, value));
      try {
        return await apiFetch<AiSettings>(aiSettings, {
          method: 'PUT', body: { ...draft, last_four: localKey.slice(-4) },
        });
      } catch (error) {
        if (value) await setEncryptedKey(userId, previous);
        throw error;
      }
    },
    onSuccess: (data) => {
      cache.setQueryData(queryKey, data);
      setKey('');
      setLocalKey(data.connection?.storage === 'browser');
    },
    onError: () => { void cache.invalidateQueries({ queryKey }); },
  });

  return (
    <form className="stack provider-fields" onSubmit={(e) => { e.preventDefault(); action.mutate('save'); }}>
      <h3>Ringkasan dan tanya jawab</h3>
      <p className="hint">Satu koneksi untuk ringkasan, tugas, tanya jawab rapat dan referensi, serta Tanya AI live. Pemakaian mengikuti tarif penyedia yang dipilih.</p>
      <Field id="text-provider" label="Penyedia model bahasa">
        <select className={inputCls} id="text-provider" value={provider} onChange={(e) => {
          setProvider(e.target.value);
          setModel(initial.providers.find((p) => p.id === e.target.value)?.default_model || '');
          setKey('');
          action.reset();
        }}>
          {initial.providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </Field>
      <Field id="text-model" label="Model ringkasan dan tanya jawab">
        <input id="text-model" className={inputCls} value={model} onChange={(e) => setModel(e.target.value)} autoComplete="off" />
      </Field>
      <Field id="text-key" label={'Kunci API ' + label}>
        <input id="text-key" className={inputCls} type="password" maxLength={512}
          value={key} autoComplete="off" spellCheck={false} onChange={(e) => setKey(e.target.value)} />
      </Field>
      <Field id="text-storage" label="Simpan kunci terenkripsi di">
        <select id="text-storage" className={inputCls} value={storage} onChange={(e) => {
          setStorage(e.target.value === 'server' ? 'server' : 'browser');
          action.reset();
        }}>
          <option value="browser">Browser ini</option>
          <option value="server">Server Recaps</option>
        </select>
      </Field>
      <p className="hint">
        {storage === 'browser'
          ? 'Browser menyimpan kunci terenkripsi. Saat memproses teks cloud, Recaps menerima kunci lewat HTTPS untuk permintaan itu saja.'
          : 'Kunci disimpan terenkripsi di server agar dapat dipakai di perangkat lain dan saat pemrosesan berjalan di latar belakang.'}
      </p>
      <p role="status" className="hint">
        {current
          ? (currentLabel || 'Penyedia') + (
            localMissing ? ' belum tersimpan di browser ini.' :
              current.connected ? ' terhubung' : ' tersimpan. Jalankan tes koneksi.')
            + ' · •••• ' + current.last_four + ' · ' + current.model
          : 'Belum ada koneksi model bahasa.'}
      </p>
      {action.error && <Alert kind="error">{messageForError(action.error)}</Alert>}
      <div className="row flex-wrap">
        <button className={btnPrimary} disabled={!model.trim() || (needsKey && !key.trim())
          || (!changed && !key.trim()) || action.isPending}>
          {current ? 'Simpan perubahan' : 'Simpan koneksi'}
        </button>
        {current && <>
          <button type="button" className={btnSecondary} disabled={localMissing || changed || !!key.trim() || action.isPending}
            onClick={() => action.mutate('test')}>Tes koneksi</button>
          <button type="button" className={btnSecondary} disabled={action.isPending}
            onClick={() => action.mutate('remove')}>Hapus kunci</button>
        </>}
      </div>
    </form>
  );
}
