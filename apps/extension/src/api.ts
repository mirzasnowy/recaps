/** Klien API Recaps untuk extension. Auth: Authorization: Bearer <token>
 * (token extension dari halaman Pengaturan web, brief 8.8/11.5). */
import { loadSettings, validateApiBase } from './settings';

export interface MeetingCreated {
  id: string;
  status: string;
}

export interface WsTicket {
  ticket: string;
  ws_url: string;
}

export interface Citation {
  ref: string;
  type: string;
  start_ms?: number;
  end_ms?: number;
  document_id?: string;
  filename?: string;
  page?: number | null;
  quote?: string;
}

async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const { token, apiBase } = await loadSettings();
  if (!token) {
    throw new Error(
      'Token belum diisi. Buka Opsi extension, tempel token dari Pengaturan web Recaps.',
    );
  }
  const res = await fetch(`${validateApiBase(apiBase)}${path}`, {
    ...init,
    cache: 'no-store',
    redirect: 'error',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
      ...(init.headers ?? {}),
    },
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { error?: { code?: string; message?: string } };
      if (body.error?.message) message = body.error.message;
      else if (body.error?.code) message = body.error.code;
    } catch {
      /* body bukan JSON: pakai status saja */
    }
    throw new Error(message);
  }
  return res;
}

export async function createLiveMeeting(title: string): Promise<MeetingCreated> {
  const res = await apiFetch('/api/v1/meetings', {
    method: 'POST',
    body: JSON.stringify({ title, source: 'live', language: 'auto', use_kb: true }),
  });
  return (await res.json()) as MeetingCreated;
}

export async function recordConsent(meetingId: string): Promise<void> {
  await apiFetch('/api/v1/consents', {
    method: 'POST',
    body: JSON.stringify({ meeting_id: meetingId, kind: 'recording_notice', version: '1' }),
  });
}

export async function requestWsTicket(meetingId: string): Promise<WsTicket> {
  const res = await apiFetch('/api/v1/live/ws-ticket', {
    method: 'POST',
    body: JSON.stringify({ meeting_id: meetingId }),
  });
  const ticket = (await res.json()) as WsTicket;
  const { apiBase } = await loadSettings();
  const base = new URL(validateApiBase(apiBase));
  const url = new URL(ticket.ws_url, base);
  if (url.protocol === 'https:') url.protocol = 'wss:';
  if (url.protocol === 'http:') url.protocol = 'ws:';
  if (
    url.username ||
    url.password ||
    url.hash ||
    (url.protocol !== 'wss:' &&
      !(url.protocol === 'ws:' && url.host === base.host && base.protocol === 'http:'))
  )
    throw new Error('Alamat server audio tidak valid atau tidak aman.');
  return { ...ticket, ws_url: url.href };
}

/** URL WebSocket final: tambahkan tiket bila ws_url belum memuatnya. */
export function wsUrlWithTicket(ticket: WsTicket): string {
  const url = new URL(ticket.ws_url);
  url.searchParams.set('ticket', ticket.ticket);
  return url.href;
}

export interface AskHandlers {
  onToken: (text: string) => void;
  onCitations: (items: Citation[]) => void;
  onDone: (qaId: number | null) => void;
  onError: (message: string) => void;
}

/** POST /ask menjawab SSE; EventSource tidak bisa POST, jadi baca
 * response.body sebagai stream (brief 7 & 12.2). */
export async function askMeeting(
  meetingId: string,
  question: string,
  handlers: AskHandlers,
  signal?: AbortSignal,
  mode: 'live' | 'post' = 'live',
): Promise<void> {
  const res = await apiFetch(`/api/v1/meetings/${meetingId}/ask`, {
    method: 'POST',
    signal,
    body: JSON.stringify({ question, use_kb: true, mode }),
  });
  if (!res.body) throw new Error('Respons kosong dari server.');
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const raw = buf.slice(0, i);
      buf = buf.slice(i + 2);
      let event = 'message';
      let data = '';
      for (const line of raw.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim();
        else if (line.startsWith('data:')) data += line.slice(5).trim();
      }
      if (!data) continue;
      const parsed = JSON.parse(data) as Record<string, unknown>;
      if (event === 'token') handlers.onToken(String(parsed.t ?? ''));
      else if (event === 'citations') handlers.onCitations((parsed.items as Citation[]) ?? []);
      else if (event === 'done')
        handlers.onDone(typeof parsed.qa_id === 'number' ? parsed.qa_id : null);
      else if (event === 'error')
        handlers.onError(String(parsed.message ?? parsed.code ?? 'Galat server.'));
    }
  }
}
