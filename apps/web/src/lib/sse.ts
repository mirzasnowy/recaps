import { ApiError } from './errors';
import { apiUrl } from './api';
import type { AiRequest } from './account-ai';

/**
 * Membaca aliran SSE dari POST (EventSource hanya mendukung GET).
 * Sesuai helper Bagian 12.2 Brief Teknis, ditambah penanganan CRLF
 * dan error seragam {error:{code,message,request_id}}.
 */
export async function streamPost(
  path: string,
  body: unknown,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  signal?: AbortSignal,
  { aiKey, aiModel }: AiRequest = {},
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      method: 'POST',
      credentials: 'include',
      signal,
      headers: {
        'Content-Type': 'application/json', Accept: 'text/event-stream',
        ...(aiKey && { 'X-Recaps-AI-Key': aiKey }),
        ...(aiModel && { 'X-Recaps-AI-Model': aiModel }),
      },
      redirect: aiKey ? 'error' : 'follow',
      body: JSON.stringify(body),
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError(0, 'network_error', 'Tidak bisa menghubungi server.');
  }
  if (!res.ok || !res.body) {
    let code = res.status === 401 ? 'not_authenticated' : 'internal_error';
    let message = '';
    let requestId: string | undefined;
    try {
      const b = (await res.json()) as { error?: { code?: string; message?: string; request_id?: string } };
      if (b.error) {
        code = b.error.code || code;
        message = b.error.message || '';
        requestId = b.error.request_id;
      }
    } catch { /* bukan JSON */ }
    throw new ApiError(res.status, code, message, requestId);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  const dispatch = (raw: string) => {
    let ev = 'message';
    let data = '';
    for (const line of raw.split(/\r?\n/)) {
      if (line.startsWith('event:')) ev = line.slice(6).trim();
      else if (line.startsWith('data:')) data += line.slice(5).trim();
    }
    if (data) {
      try { onEvent(ev, JSON.parse(data) as Record<string, unknown>); } catch { /* abaikan baris rusak */ }
    }
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i: number;
    while ((i = buf.search(/\r?\n\r?\n/)) >= 0) {
      const sepLen = buf.startsWith('\r\n\r\n', i) ? 4 : 2;
      const raw = buf.slice(0, i);
      buf = buf.slice(i + sepLen);
      dispatch(raw);
    }
  }
  if (buf.trim()) dispatch(buf);
}
