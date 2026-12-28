import type { User } from './types';
import { ApiError } from './errors';

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE ??
  (process.env.NODE_ENV === 'development'
    ? typeof window !== 'undefined' && window.location.hostname === '127.0.0.1'
      ? 'http://127.0.0.1:8000'
      : 'http://localhost:8000'
    : '')
).replace(/\/+$/, '');

export function apiUrl(path: string): string {
  return `${API_BASE}/api/v1${path.startsWith('/') ? path : `/${path}`}`;
}

export const GOOGLE_LOGIN_URL = apiUrl('/auth/google');

async function parseError(res: Response): Promise<ApiError> {
  let code = res.status === 401 ? 'not_authenticated' : 'internal_error';
  let message = '';
  let requestId: string | undefined;
  try {
    const body = (await res.json()) as {
      error?: { code?: string; message?: string; request_id?: string };
      detail?: unknown;
    };
    if (body.error) {
      code = body.error.code || code;
      message = body.error.message || '';
      requestId = body.error.request_id;
    } else if (typeof body.detail === 'string') {
      message = body.detail;
    }
  } catch {
    /* body bukan JSON */
  }
  return new ApiError(res.status, code, message, requestId);
}

export interface ApiOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  aiKey?: string;
  aiModel?: string;
}

/** Semua panggilan API: cookie sesi lewat credentials:'include'. */
export async function apiFetch<T>(path: string, opts: ApiOptions = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      method: opts.method || 'GET',
      credentials: 'include',
      cache: 'no-store',
      signal: opts.signal,
      headers: {
        ...(opts.body !== undefined && !(opts.body instanceof FormData) && { 'Content-Type': 'application/json' }),
        ...(opts.aiKey && { 'X-Recaps-AI-Key': opts.aiKey }),
        ...(opts.aiModel && { 'X-Recaps-AI-Model': opts.aiModel }),
      },
      redirect: opts.aiKey ? 'error' : 'follow',
      body: opts.body instanceof FormData ? opts.body : opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError(0, 'network_error', 'Tidak bisa menghubungi server.');
  }
  if (!res.ok) throw await parseError(res);
  if (path === '/auth/logout' || (path === '/me' && opts.method === 'DELETE')) {
    navigator.serviceWorker?.controller?.postMessage({ type: 'CLEAR_SHARE' });
    if ('caches' in window) await caches.delete('recaps-share').catch(() => false);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  if (!text) return undefined as T;
  return JSON.parse(text) as T;
}

/** Untuk unduhan (ekspor data): kembalikan Blob mentah. */
export async function apiFetchBlob(path: string): Promise<Blob> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), { credentials: 'include' });
  } catch {
    throw new ApiError(0, 'network_error', 'Tidak bisa menghubungi server.');
  }
  if (!res.ok) throw await parseError(res);
  return res.blob();
}

/**
 * PUT file ke presigned URL dengan progres (fetch belum memberi progres upload).
 * Header dari respons upload-url diteruskan apa adanya.
 */
export function putFileWithProgress(
  url: string,
  file: Blob,
  headers: Record<string, string> | undefined,
  onProgress: (pct: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', url);
    const hdrs =
      headers && Object.keys(headers).length ? headers : file.type ? { 'Content-Type': file.type } : {};
    for (const [k, v] of Object.entries(hdrs)) {
      try {
        xhr.setRequestHeader(k, v);
      } catch {
        /* header terlarang diabaikan browser */
      }
    }
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve();
      else
        reject(
          new ApiError(xhr.status, 'upload_failed', `Unggahan ditolak penyimpanan (HTTP ${xhr.status}).`),
        );
    };
    xhr.onerror = () =>
      reject(new ApiError(0, 'network_error', 'Unggahan gagal. Periksa koneksi, lalu coba lagi.'));
    xhr.send(file);
  });
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

export async function currentUser(): Promise<User> {
  const { user } = await apiFetch<{ user: User }>('/me');
  return user;
}
