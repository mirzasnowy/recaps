/** Side panel: tombol Rekam/Berhenti, banner persetujuan + indikator
 * rekaman, transkrip live, kotak Tanya (SSE), sitasi, status koneksi.
 * Toast deteksi rapat: Rekam / Abaikan / Jangan tanya lagi di situs ini. */
import { askMeeting, createLiveMeeting, requestWsTicket, wsUrlWithTicket, type Citation } from './api';
import {
  getRecordingState,
  type DetectedMeeting,
  type ExtMessage,
  type RecordingState,
} from './messages';
import { loadSettings, saveSettings } from './settings';

function el<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Elemen #${id} tidak ditemukan`);
  return node as T;
}

const statusEl = el<HTMLParagraphElement>('status');
const transcriptEl = el<HTMLDivElement>('transcript');
const partialEl = el<HTMLParagraphElement>('partial');
const recordBtn = el<HTMLButtonElement>('record');
const pauseBtn = el<HTMLButtonElement>('pause');
const stopBtn = el<HTMLButtonElement>('stop');
const recBanner = el<HTMLDivElement>('rec-banner');
const timerEl = el<HTMLSpanElement>('timer');
const detectedEl = el<HTMLDivElement>('detected');
const questionEl = el<HTMLTextAreaElement>('question');
const answerEl = el<HTMLDivElement>('answer');
const citationsEl = el<HTMLDivElement>('citations');

let meetingId: string | null = null;
let paused = false;
let timer: number | null = null;
let detected: DetectedMeeting | null = null;

function setStatus(text: string): void {
  statusEl.textContent = text;
}

function fmtTime(ms: number): string {
  const totalSec = Math.floor(ms / 1000);
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function renderRecording(state: RecordingState): void {
  meetingId = state.meetingId ?? meetingId;
  recordBtn.classList.toggle('hidden', state.recording);
  pauseBtn.classList.toggle('hidden', !state.recording);
  stopBtn.classList.toggle('hidden', !state.recording);
  // Banner rekaman tidak bisa disembunyikan selama merekam,
  // termasuk saat auto-start per domain (brief 11.4).
  recBanner.classList.toggle('hidden', !state.recording);
  if (timer !== null) window.clearInterval(timer);
  timer = null;
  if (state.recording && state.startedAt) {
    const startedAt = state.startedAt;
    const tick = (): void => {
      timerEl.textContent = fmtTime(Date.now() - startedAt);
    };
    tick();
    timer = window.setInterval(tick, 1000);
    setStatus(
      state.autoStarted
        ? 'Merekam (dimulai otomatis sesuai pengaturan domain).'
        : 'Merekam…',
    );
  }
}

async function refreshState(): Promise<void> {
  renderRecording(await getRecordingState());
  const raw = await chrome.storage.session.get('detected');
  detected = (raw.detected as DetectedMeeting | undefined) ?? null;
  const state = await getRecordingState();
  detectedEl.classList.toggle('hidden', !detected || state.recording);
}

async function startRecording(tabId?: number): Promise<void> {
  recordBtn.disabled = true;
  try {
    const settings = await loadSettings();
    let targetTabId = tabId;
    let title = 'Rapat dari extension';
    if (targetTabId === undefined) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!tab?.id) throw new Error('Tab aktif tidak ditemukan.');
      targetTabId = tab.id;
      if (tab.title) title = tab.title;
    }
    setStatus('Membuat rapat…');
    const meeting = await createLiveMeeting(title);
    meetingId = meeting.id;
    const ticket = await requestWsTicket(meeting.id);
    const msg: ExtMessage = {
      type: 'START_CAPTURE',
      tabId: targetTabId,
      meetingId: meeting.id,
      ticket: ticket.ticket,
      wsUrl: wsUrlWithTicket(ticket),
      includeMic: settings.includeMic,
    };
    const res = (await chrome.runtime.sendMessage(msg)) as { ok: boolean; error?: string };
    if (!res.ok) throw new Error(res.error ?? 'Gagal memulai capture.');
    detectedEl.classList.add('hidden');
    await chrome.storage.session.remove('detected');
    setStatus('Menghubungkan…');
  } catch (e) {
    setStatus(`Gagal merekam: ${e instanceof Error ? e.message : String(e)}`);
  } finally {
    recordBtn.disabled = false;
    await refreshState();
  }
}

recordBtn.addEventListener('click', () => void startRecording());
stopBtn.addEventListener('click', () => {
  void (async () => {
    const msg: ExtMessage = { type: 'STOP_CAPTURE' };
    await chrome.runtime.sendMessage(msg).catch(() => undefined);
    paused = false;
    pauseBtn.textContent = 'Jeda';
    partialEl.textContent = '';
    setStatus('Rekaman berhenti. Ringkasan dibuat di server.');
    await refreshState();
  })();
});
pauseBtn.addEventListener('click', () => {
  void (async () => {
    paused = !paused;
    const msg: ExtMessage = { type: paused ? 'PAUSE_CAPTURE' : 'RESUME_CAPTURE' };
    await chrome.runtime.sendMessage(msg).catch(() => undefined);
    pauseBtn.textContent = paused ? 'Lanjut' : 'Jeda';
    setStatus(paused ? 'Dijeda.' : 'Merekam…');
  })();
});
el<HTMLButtonElement>('open-options').addEventListener('click', () => {
  void chrome.runtime.openOptionsPage();
});

el<HTMLButtonElement>('detected-record').addEventListener('click', () => {
  if (detected) void startRecording(detected.tabId);
});
el<HTMLButtonElement>('detected-dismiss').addEventListener('click', () => {
  void (async () => {
    detectedEl.classList.add('hidden');
    await chrome.storage.session.remove('detected');
  })();
});
el<HTMLButtonElement>('detected-never').addEventListener('click', () => {
  void (async () => {
    if (detected) {
      const settings = await loadSettings();
      await saveSettings({
        neverAskDomains: [...new Set([...settings.neverAskDomains, detected.domain])],
      });
      await chrome.action.setBadgeText({ tabId: detected.tabId, text: '' });
    }
    detectedEl.classList.add('hidden');
    await chrome.storage.session.remove('detected');
  })();
});

function addFinalSegment(startMs: number, text: string): void {
  const p = document.createElement('p');
  p.className = 'seg';
  const ts = document.createElement('span');
  ts.className = 'ts';
  ts.textContent = `[${fmtTime(startMs)}]`;
  p.append(ts, document.createTextNode(text));
  transcriptEl.insertBefore(p, partialEl);
  transcriptEl.scrollTop = transcriptEl.scrollHeight;
}

chrome.runtime.onMessage.addListener((msg: ExtMessage) => {
  if (!('target' in msg) || msg.target !== 'sidepanel') return;
  if (msg.type === 'WS_EVENT') {
    const ev = msg.event;
    if (ev.type === 'ready') setStatus('Terhubung. Merekam…');
    else if (ev.type === 'partial') partialEl.textContent = ev.text;
    else if (ev.type === 'final') {
      partialEl.textContent = '';
      addFinalSegment(ev.start_ms, ev.text);
    } else if (ev.type === 'warning')
      setStatus(`Peringatan: ${ev.code}${ev.lag_ms ? ` (lag ${ev.lag_ms} ms)` : ''}`);
    else if (ev.type === 'error') setStatus(`Galat: ${ev.message ?? ev.code}`);
    else if (ev.type === 'closed') setStatus('Sesi ditutup server.');
  } else if (msg.type === 'CAPTURE_STATUS') {
    if (msg.status === 'connected') setStatus('Menghubungkan ke server…');
    else if (msg.status === 'stopped') {
      partialEl.textContent = '';
      void refreshState();
    } else if (msg.detail) setStatus(msg.detail);
  }
});

chrome.storage.session.onChanged.addListener(() => void refreshState());

function renderCitations(items: Citation[]): void {
  citationsEl.textContent = '';
  if (items.length === 0) return;
  const label = document.createElement('div');
  label.textContent = 'Sitasi:';
  citationsEl.append(label);
  for (const item of items) {
    const line = document.createElement('div');
    line.textContent =
      (item.type === 'transcript' || item.type === 'live') && item.start_ms !== undefined
        ? `[${item.ref}] transkrip ${fmtTime(item.start_ms)}`
        : `[${item.ref}] ${item.filename ?? 'dokumen'}${item.page ? ` hal. ${item.page}` : ''}`;
    citationsEl.append(line);
  }
}

el<HTMLButtonElement>('ask').addEventListener('click', () => {
  void (async () => {
    const question = questionEl.value.trim();
    if (!question) return;
    if (!meetingId) {
      const state = await getRecordingState();
      meetingId = state.meetingId;
    }
    if (!meetingId) {
      answerEl.textContent = 'Mulai rekam dulu, lalu bertanya di sini.';
      return;
    }
    answerEl.textContent = '';
    citationsEl.textContent = '';
    try {
      await askMeeting(meetingId, question, {
        onToken: (t) => {
          answerEl.textContent += t;
        },
        onCitations: renderCitations,
        onDone: () => undefined,
        onError: (m) => {
          answerEl.textContent += `\nGalat: ${m}`;
        },
      });
    } catch (e) {
      answerEl.textContent = `Gagal bertanya: ${e instanceof Error ? e.message : String(e)}`;
    }
  })();
});

void refreshState();
