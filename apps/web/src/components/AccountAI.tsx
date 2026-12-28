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
  if (!state.data.providers?.length)
    return <Alert kind="warn">Daftar penyedia belum tersedia. Coba muat ulang halaman.</Alert>;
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
  const [catalogError, setCatalogError] = useState('');
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogReady, setCatalogReady] = useState(false);
  const [catalogAttempt, setCatalogAttempt] = useState(0);
  const [testing, setTesting] = useState(false);
  const [testNotice, setTestNotice] = useState('');
  const [testError, setTestError] = useState('');
  const [backupWarning, setBackupWarning] = useState(false);
  const value = key.trim();
  const validKey = /^[!-~]{4,512}$/.test(value);
  const providerInfo = initial.providers.find((option) => option.id === provider);
  const label = providerInfo?.label || 'penyedia';
  const preferred = providerInfo?.default_model;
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
  const localMissing = current?.storage === 'browser' && localKey === false;
  const savedProvider = current?.provider;
  const savedModel = current?.model;
  const savedKeyAvailable = !!current && (location === 'server' || localKey === true);
  const usingSavedKey = !value && provider === savedProvider && savedKeyAvailable;
  useEffect(() => {
    if (!provider || (!validKey && !usingSavedKey)) return;
    let active = true;
    const abort = new AbortController();
    let deadline: number | undefined;
    const timer = window.setTimeout(async () => {
      setCatalogLoading(true);
      setCatalogError('');
      setCatalogReady(false);
      deadline = window.setTimeout(() => abort.abort(), 15000);
      try {
        // Catalogs are scoped to a provider and key, independent of the
        // selected model. Older browser records contain only the encrypted key.
        const savedKey = usingSavedKey ? await getBrowserKey(userId).catch(() => undefined) : undefined;
        if (!active) return;
        const { models: available } = await apiFetch<{ models: string[] }>(aiSettings + '/models', {
          method: 'POST', body: { provider, ...(validKey ? { key: value } : {}) },
          signal: abort.signal, aiKey: savedKey?.slice(-4) === ending ? savedKey : undefined,
        });
        if (!active) return;
        setModels(available);
        setCatalogReady(true);
        setModel((previous) => available.includes(previous) ? previous :
          preferred && available.includes(preferred) ? preferred : '');
      } catch (error) {
        if (active) setCatalogError(abort.signal.aborted
          ? 'Penyedia terlalu lama merespons. Periksa kunci dan koneksi lalu coba lagi.'
          : messageForError(error));
      } finally {
        clearTimeout(deadline);
        if (active) setCatalogLoading(false);
      }
    }, usingSavedKey ? 0 : 650);
    return () => {
      active = false;
      clearTimeout(timer);
      clearTimeout(deadline);
      abort.abort();
    };
  }, [preferred, provider, validKey, value, usingSavedKey, userId, ending, location, catalogAttempt]);

  function resetCatalog() {
    setModels([]);
    setCatalogReady(false);
    setCatalogLoading(false);
    setCatalogError('');
    setTestNotice('');
    setTestError('');
    setBackupWarning(false);
    action.reset();
  }

  async function testSaved(connection: Connection, afterSave = false) {
    setTesting(true);
    setTestError('');
    setTestNotice('');
    try {
      const request = await accountAiRequest(userId, connection);
      const tested = await apiFetch<AiSettings>(aiSettings + '/test', {
        method: 'POST', ...request, signal: AbortSignal.timeout(18000),
      });
      cache.setQueryData(queryKey, tested);
      const modelNotice = tested.reported_model
        ? 'Penyedia melaporkan model ' + tested.reported_model + '.'
        : 'Model pilihan menjawab. Penyedia tidak melaporkan ID model.';
      setTestNotice('Tes koneksi berhasil. Model menjawab melalui kunci ' +
        (tested.source === 'browser' ? 'browser. ' : 'server. ') + modelNotice);
    } catch (error) {
      setTestError((afterSave ? 'Koneksi disimpan, tetapi model gagal menjawab. ' :
        'Tes koneksi gagal. ') + messageForError(error));
      void cache.invalidateQueries({ queryKey });
    } finally {
      setTesting(false);
    }
  }

  const action = useMutation({
    mutationFn: async (operation: 'save' | 'remove') => {
      if (operation === 'remove') {
        const result = await apiFetch<AiSettings>(aiSettings, { method: 'DELETE' });
        await setEncryptedKey(userId).catch(() => {});
        return result;
      }
      const draft = { provider, model, storage };
      if (usingSavedKey && current) {
        const previous = await getEncryptedKey(userId).catch(() => undefined);
        const selection = { ...draft, last_four: current.last_four };
        if (storage === 'browser' && !previous) {
          throw new Error('Kunci belum tersimpan di browser ini. Masukkan kunci untuk mengganti model.');
        }
        if (previous) await setEncryptedKey(userId, { ...previous, connection: selection });
        try {
          return await apiFetch<AiSettings>(aiSettings, { method: 'PUT', body: selection });
        } catch (error) {
          if (previous) await setEncryptedKey(userId, previous);
          throw error;
        }
      }
      const selection = { ...draft, last_four: value.slice(-4) };
      if (storage === 'server') {
        const result = await apiFetch<AiSettings>(aiSettings, {
          method: 'PUT', body: { ...draft, key: value },
        });
        try {
          await setEncryptedKey(userId, await encryptBrowserKey(userId, value, selection));
        } catch {
          setBackupWarning(true);
        }
        return result;
      }
      const previous = await getEncryptedKey(userId);
      await setEncryptedKey(userId, await encryptBrowserKey(userId, value, selection));
      try {
        return await apiFetch<AiSettings>(aiSettings, {
          method: 'PUT', body: selection,
        });
      } catch (error) {
        await setEncryptedKey(userId, previous);
        throw error;
      }
    },
    onSuccess: async (data, op) => {
      cache.setQueryData(queryKey, data);
      void cache.invalidateQueries({ queryKey: ['browser-ai', userId] });
      setKey('');
      setLocalKey(data.connection?.storage === 'browser');
      if (op === 'remove' || !usingSavedKey) setCatalogReady(false);
      setTestError('');
      setTestNotice('');
      if (op === 'save' && data.connection) await testSaved(data.connection, true);
    },
    onError: () => { void cache.invalidateQueries({ queryKey }); },
  });

  const busy = testing || action.isPending;
  const canChangeModel = usingSavedKey && storage === current?.storage && model !== savedModel;
  const canSave = !busy && (validKey || canChangeModel) && catalogReady && models.includes(model);
  const options = validKey || usingSavedKey ? models : [];
  return (
    <form className="stack provider-fields" onSubmit={(event) => {
      event.preventDefault();
      if (canSave) action.mutate('save');
    }}>
      <h3>Ringkasan dan tanya jawab</h3>
      <p className="hint">Satu koneksi untuk ringkasan, tugas, tanya jawab rapat dan referensi, serta Tanya AI live. Pemakaian mengikuti tarif penyedia yang dipilih.</p>
      <Field id="text-provider" label="Penyedia model bahasa">
        <select className={inputCls} id="text-provider" disabled={busy} value={provider} onChange={(e) => {
          setProvider(e.target.value);
          setModel(current?.provider === e.target.value ? current.model : '');
          setKey('');
          resetCatalog();
        }}>
          {initial.providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </Field>
      <Field id="text-key" label={'Kunci API ' + label}>
        <input id="text-key" className={inputCls} type="password" maxLength={512}
          value={key} disabled={busy} autoComplete="off" spellCheck={false} onChange={(e) => {
            setKey(e.target.value);
            resetCatalog();
          }} />
      </Field>
      <Field id="text-model" label="Model ringkasan dan tanya jawab">
        <select id="text-model" className={inputCls} value={model} disabled={busy || !options.length}
          onChange={(e) => setModel(e.target.value)}>
          <option value="">
            {options.length ? 'Pilih model' : catalogError ? 'Daftar model gagal dimuat' :
              catalogReady ? 'Daftar model teks kosong' :
              usingSavedKey || validKey ? 'Memuat model dari penyedia' :
              current?.provider === provider && location === 'browser' && localKey === null
                ? 'Membuka kunci tersimpan' : 'Masukkan kunci untuk memuat model'}
          </option>
          {options.map((id) => <option key={id} value={id}>{id}</option>)}
        </select>
      </Field>
      {catalogLoading && <p role="status">Memuat daftar model…</p>}
      {catalogReady && !!models.length && provider === 'groq' &&
        <p className="hint">Tes koneksi memastikan izin menjalankan model untuk kunci ini.</p>}
      {catalogReady && !models.length &&
        <Alert kind="warn">Penyedia belum mengembalikan model teks.</Alert>}
      {catalogError && (
        <Alert kind="error">
          {catalogError}{' '}
          <button type="button" className="underline" onClick={() => {
            setCatalogError('');
            setCatalogAttempt((value) => value + 1);
          }}>Muat ulang daftar model</button>
        </Alert>
      )}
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
              current.connected ? ' terhubung' : ' tersimpan. Koneksi model belum lulus.')
            + ' · •••• ' + current.last_four + ' · ' + current.model
          : 'Belum ada koneksi model bahasa.'}
      </p>
      {testing && <p role="status">Menunggu jawaban model dari penyedia…</p>}
      {testNotice && <p role="status">{testNotice}</p>}
      {testError && <Alert kind="error">{testError}</Alert>}
      {backupWarning && <Alert kind="warn">Cadangan kunci di browser tidak bisa disimpan.</Alert>}
      {action.error && <Alert kind="error">{messageForError(action.error)}</Alert>}
      <div className="row flex-wrap">
        <button className={btnPrimary} disabled={!canSave}>Simpan</button>
        {current && (
          <button type="button" className={btnSecondary}
            disabled={busy || (current.storage === 'browser' && localKey !== true)}
            onClick={() => { void testSaved(current); }}>
            Tes koneksi
          </button>
        )}
      </div>
      {current && (
        <details className="hint">
          <summary>Kelola koneksi tersimpan</summary>
          <button type="button" className={btnSecondary} disabled={busy}
            onClick={() => action.mutate('remove')}>Hapus kunci</button>
        </details>
      )}
    </form>
  );
}
