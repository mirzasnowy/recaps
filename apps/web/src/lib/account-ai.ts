import { useQuery } from '@tanstack/react-query';
import { apiFetch } from './api';
import { providers, type Provider } from './device-ai';

export const aiSettings = '/settings/llm';
export type Connection = {
  provider: string;
  model: string;
  storage: 'browser' | 'server';
  last_four: string;
  connected: boolean;
};
export type AiSettings = {
  connection: Connection | null;
  providers: { id: string; label: string; default_model: string }[];
  source?: "browser" | "server";
  reported_model?: string | null;
};
type EncryptedKey = {
  cipher: ArrayBuffer;
  iv: Uint8Array<ArrayBuffer>;
  key: CryptoKey;
  connection?: Pick<Connection, 'provider' | 'model' | 'last_four'>;
};
export type AiRequest = { aiKey?: string; aiModel?: string };

async function openVault(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open('recaps-account-ai', 1);
    req.onupgradeneeded = () => { req.result.createObjectStore('connections'); };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(new Error('Penyimpanan terenkripsi browser tidak tersedia.'));
    req.onblocked = () => reject(new Error('Tutup tab Recaps lain lalu coba lagi.'));
  });
}

async function vault<T>(
  mode: IDBTransactionMode, operation: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await openVault();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction('connections', mode);
      const request = operation(transaction.objectStore('connections'));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(new Error('Kunci terenkripsi tidak dapat disimpan atau dibaca.'));
    });
  } finally {
    db.close();
  }
}

export async function getEncryptedKey(user: string): Promise<EncryptedKey | undefined> {
  return vault('readonly', (store) => store.get(user));
}

export async function setEncryptedKey(user: string, value?: EncryptedKey) {
  if (value) await vault('readwrite', (store) => store.put(value, user));
  else await vault('readwrite', (store) => store.delete(user));
}

export async function encryptBrowserKey(user: string, value: string,
  connection?: EncryptedKey['connection']): Promise<EncryptedKey> {
  const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = new TextEncoder();
  const cipher = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv, additionalData: data.encode(user) }, key, data.encode(value),
  );
  return { key, iv, cipher, connection };
}

async function decryptBrowserKey(user: string, record: EncryptedKey): Promise<string> {
  const decrypted = await crypto.subtle.decrypt({
    name: 'AES-GCM', iv: record.iv, additionalData: new TextEncoder().encode(user),
  }, record.key, record.cipher);
  return new TextDecoder().decode(decrypted);
}

export async function getBrowserKey(user?: string | null): Promise<string | undefined> {
  if (!user) return;
  const record = await getEncryptedKey(user);
  if (record) return decryptBrowserKey(user, record);
}

type ModelIdentity = Pick<Connection, 'provider' | 'model' | 'last_four'>;
export const missingBrowserKey = 'Kunci tidak tersedia di browser ini. Masukkan lagi di Atur AI.';

// Only return key material to the immediate caller. Query caches hold metadata only.
async function openBrowserConnection(user: string, current?: Connection | null) {
  const record = await getEncryptedKey(user);
  const selected = current ?? record?.connection;
  if (!record || !selected) return;
  if (record.connection && record.connection.provider !== selected.provider) return;
  const key = await decryptBrowserKey(user, record);
  if (!key || key.slice(-4) !== selected.last_four) return;
  return { key, selected };
}

export async function accountAiRequest(
  user?: string | null, connection?: Connection | null,
): Promise<AiRequest> {
  const opened = user ? await openBrowserConnection(user, connection).catch(() => undefined) : undefined;
  if (!opened) {
    if (connection?.storage === 'browser') throw new Error(missingBrowserKey);
    return {};
  }
  return { aiKey: opened.key, aiModel: opened.selected.provider + '/' + opened.selected.model };
}

function useBrowserAi(user?: string | null, current?: Connection | null) {
  return useQuery({
    queryKey: ['browser-ai', user, current?.provider, current?.model, current?.last_four, current?.storage],
    queryFn: async (): Promise<ModelIdentity | null> => {
      if (!user) return null;
      const opened = await openBrowserConnection(user, current);
      if (!opened) return null;
      const { provider, model, last_four } = opened.selected;
      return { provider, model, last_four };
    },
    enabled: !!user && current?.storage !== 'server',
    retry: false,
    staleTime: 0,
  });
}

export function useAiSettings(user?: string | null) {
  return useQuery({
    queryKey: ['account-ai', user],
    queryFn: () => apiFetch<AiSettings>(aiSettings),
    enabled: !!user,
    retry: false,
  });
}


export function useTextConnection(user?: string | null) {
  const cloud = useAiSettings(user);
  const configured = cloud.data?.connection;
  const browser = useBrowserAi(user, configured);
  const checking = !!user && (cloud.isPending || (configured?.storage !== 'server' && browser.isPending));
  const selection = checking ? null : configured?.storage === 'server' ? configured :
    browser.isError ? null : browser.data;
  const missing = !checking && configured?.storage === 'browser' && !selection;
  const connection = selection ? configured : null;
  const label = cloud.data?.providers?.find((provider) => provider.id === selection?.provider)?.label
    ?? (selection ? providers[selection.provider as Provider]?.[0] ?? selection.provider : undefined);
  return { cloud, browser, connection, selection, label, checking, missing };
}
