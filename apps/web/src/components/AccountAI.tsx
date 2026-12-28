'use client';

import { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  accountAiRequest, aiSettings, encryptBrowserKey, getBrowserKey, getEncryptedKey, setEncryptedKey,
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
  const [model, setModel] = useState(initial.connection?.model || '');
  const [models, setModels] = useState<string[]>([]);
  const [storage, setStorage] = useState<Connection['storage']>(initial.connection?.storage || 'browser');
  const [key, setKey] = useState('');
  const [testNotice, setTestNotice] = useState('');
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
  const catalog = useMutation({
    mutationFn: async () => {
      const value = key.trim();
      const aiKey = !value && current?.provider === provider && current.storage === 'browser'
        ? await getBrowserKey(userId) : undefined;
      return apiFetch<{ models: string[] }>(aiSettings + '/models', {
        method: 'POST', aiKey, body: { provider, ...(value && { key: value }) },
      });
    },
    onSuccess: ({ models: available }) => {
      setModels(available);
      const preferred = initial.providers.find((p) => p.id === provider)?.default_model;
      setModel((previous) => available.includes(previous) ? previous :
        preferred && available.includes(preferred) ? preferred : '');
    },
  });
  const action = useMutation({
    mutationFn: async (operation: 'save' | 'test' | 'remove') => {
      if (operation === 'test') {
        const request = await accountAiRequest(userId, current);
        if (current?.storage === 'browser' && !request.aiKey)
          throw new Error('Kunci belum tersimpan di browser ini.');
        return apiFetch<AiSettings>(aiSettings + '/test', {
          method: 'POST', ...request, signal: AbortSignal.timeout(18000),
        });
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
        if (value) {
          await setEncryptedKey(userId, await encryptBrowserKey(userId, value, {
            ...draft, last_four: value.slice(-4),
          })).catch(() => {});
        } else {
          const backup = await getEncryptedKey(userId).catch(() => undefined);
          if (backup) await setEncryptedKey(userId, { ...backup, connection: {
            ...draft, last_four: result.connection?.last_four || '',
          } }).catch(() => {});
        }
        return result;
      }
      const previous = await getEncryptedKey(userId);
      const localKey = value || await getBrowserKey(userId);
      if (!localKey || !/^[!-~]{4,512}$/.test(localKey)) throw new Error('Masukkan kunci API yang valid.');
      const selection = { ...draft, last_four: localKey.slice(-4) };
      await setEncryptedKey(userId, value || !previous
        ? await encryptBrowserKey(userId, localKey, selection)
        : { ...previous, connection: selection });
      try {
        return await apiFetch<AiSettings>(aiSettings, {
          method: 'PUT', body: { ...draft, last_four: localKey.slice(-4) },
        });
      } catch (error) {
        await setEncryptedKey(userId, previous);
        throw error;
      }
    },
    onSuccess: (data, op) => {
      cache.setQueryData(queryKey, data);
      void cache.invalidateQueries({ queryKey: ['browser-ai', userId] });
      setTestNotice(op === 'test' ? 'Tes koneksi berhasil. Respons model diterima lewat ' +
        (data.source === 'browser' ? 'kunci browser.' : 'kunci server.') : '');
      setKey('');
      setLocalKey(data.connection?.storage === 'browser');
    },
    onError: () => { setTestNotice(''); void cache.invalidateQueries({ queryKey }); },
  });

  const busy = catalog.isPending || action.isPending;
  const loadFirst = models.length === 0 && (!!key.trim() || !current || current.provider !== provider);
  const options = models.length ? models : current?.provider === provider ? [current.model] : [];
  return (
    <form className="stack provider-fields" onSubmit={(e) => {
      e.preventDefault();
      if (busy) return;
      if (loadFirst) catalog.mutate();
      else if (model && (!needsKey || key.trim())) action.mutate('save');
    }}>
      <h3>Ringkasan dan tanya jawab</h3>
      <p className="hint">Satu koneksi untuk ringkasan, tugas, tanya jawab rapat dan referensi, serta Tanya AI live. Pemakaian mengikuti tarif penyedia yang dipilih.</p>
      <Field id="text-provider" label="Penyedia model bahasa">
        <select className={inputCls} id="text-provider" disabled={busy} value={provider} onChange={(e) => {
          setProvider(e.target.value);
          setModel(current?.provider === e.target.value ? current.model : '');
          setModels([]);
          catalog.reset();
          setKey('');
          action.reset();
        }}>
          {initial.providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </Field>
      <Field id="text-key" label={'Kunci API ' + label}>
        <input id="text-key" className={inputCls} type="password" maxLength={512}
          value={key} disabled={busy} autoComplete="off" spellCheck={false} onChange={(e) => {
            setKey(e.target.value);
            setModels([]);
            catalog.reset();
          }} />
      </Field>
      <Field id="text-model" label="Model ringkasan dan tanya jawab">
        <select id="text-model" className={inputCls} value={model} disabled={busy || !options.length}
          onChange={(e) => setModel(e.target.value)}>
          <option value="">{options.length ? 'Pilih model' : 'Muat daftar model dari penyedia'}</option>
          {options.map((id) => <option key={id} value={id}>{id}</option>)}
        </select>
      </Field>
      {!loadFirst && (
        <button type="button" className="text-action"
          disabled={busy || (!key.trim() && (!current || current.provider !== provider || localMissing))}
          onClick={() => catalog.mutate()}>
          Perbarui daftar model
        </button>
      )}
      {catalog.isSuccess && !models.length && <Alert kind="warn">Penyedia belum mengembalikan model teks.</Alert>}
      {catalog.error && <Alert kind="error">{messageForError(catalog.error)}</Alert>}
      <Field id="text-storage" label="Simpan kunci terenkripsi di">
        <select id="text-storage" className={inputCls} disabled={busy} value={storage} onChange={(e) => {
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
          : 'Kunci terenkripsi di server untuk pemrosesan latar belakang. Browser ini menyimpan salinan terenkripsi untuk cadangan jika server gagal.'}
      </p>
      <p role="status" className="hint">
        {current
          ? (currentLabel || 'Penyedia') + (
            localMissing ? ' belum tersimpan di browser ini.' :
              current.connected ? ' terhubung' : ' tersimpan. Jalankan tes koneksi.')
            + ' · •••• ' + current.last_four + ' · ' + current.model
          : 'Belum ada koneksi model bahasa.'}
      </p>
      {action.isPending && action.variables === 'test' && (
        <p role="status">Menunggu jawaban model dari penyedia…</p>
      )}
      {testNotice && <p role="status">{testNotice}</p>}
      {action.error && <Alert kind="error">{messageForError(action.error)}</Alert>}
      <div className="row flex-wrap">
        <button className={btnPrimary} disabled={busy || (loadFirst ? !key.trim() :
          !model || (needsKey && !key.trim()) || (!changed && !key.trim()))}>
          {catalog.isPending ? 'Memuat model…' : loadFirst ? 'Muat daftar model' :
            current ? 'Simpan perubahan' : 'Simpan koneksi'}
        </button>
        {current && <>
          <button type="button" className={btnSecondary} disabled={localMissing || changed || !!key.trim() || busy}
            onClick={() => { setTestNotice(''); action.mutate('test'); }}>Tes koneksi</button>
          <button type="button" className={btnSecondary} disabled={busy}
            onClick={() => action.mutate('remove')}>Hapus kunci</button>
        </>}
      </div>
    </form>
  );
}
