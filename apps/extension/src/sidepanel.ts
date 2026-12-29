'use strict';
import './screen.css';
import {
  askMeeting,
  createLiveMeeting,
  recordConsent,
  requestWsTicket,
  wsUrlWithTicket,
  type Citation,
} from './api';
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

const status = el('status');
const transcript = el('transcript');
const partial = el('partial');
const consent = el<HTMLInputElement>('consent-confirmed');
const record = el<HTMLButtonElement>('record');
const pause = el<HTMLButtonElement>('pause');
const stop = el<HTMLButtonElement>('stop');
const question = el<HTMLTextAreaElement>('question');
const ask = el<HTMLButtonElement>('ask');
const answer = el('answer');
const citations = el('citations');
const banner = el('rec-banner');
const timerDisplay = el('timer');
const detectedCard = el('detected');

let state: RecordingState | undefined;
let detected: DetectedMeeting | null = null;
let selectedTab: number | undefined;
let starting = false;
let asking = false;
let timer: number | undefined;
let request: AbortController | undefined;
const segments = new Map<number, HTMLParagraphElement>();

function displayStatus(message: string, error = false): void {
  status.textContent = message;
  status.dataset.kind = error ? 'error' : 'info';
}

function formatTime(ms: number): string {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return [Math.floor(seconds / 60), seconds % 60]
    .map((part) => String(part).padStart(2, '0'))
    .join(':');
}

function updateControls(): void {
  const recording = !!state?.recording;
  record.disabled = !consent.checked || starting;
  record.hidden = recording;
  el('consent').hidden = recording;
  detectedCard.hidden = !detected || recording;
  pause.hidden = stop.hidden = banner.hidden = !recording;
  pause.textContent = state?.paused ? 'Lanjut' : 'Jeda';
  el('recording-label').textContent = state?.paused ? 'Dijeda' : 'Merekam';
  banner.dataset.state = state?.paused ? 'paused' : 'recording';
  ask.disabled = asking || !state?.meetingId || !question.value.trim();
  const started = state?.startedAt;
  window.clearInterval(timer);
  if (recording && started) {
    const tick = () => {
      timerDisplay.textContent = formatTime(Date.now() - started);
    };
    tick();
    timer = window.setInterval(tick, 1000);
  }
}

async function refresh(): Promise<void> {
  const next = await getRecordingState();
  const raw = await chrome.storage.session.get('detected');
  state = next;
  detected = (raw.detected as DetectedMeeting | undefined) ?? null;
  updateControls();
}

async function send(message: ExtMessage): Promise<void> {
  const response = (await chrome.runtime.sendMessage(message)) as
    | { ok: boolean; error?: string }
    | undefined;
  if (!response?.ok) throw new Error(response?.error || 'Tindakan gagal. Coba lagi.');
}

consent.addEventListener('change', updateControls);
question.addEventListener('input', updateControls);
record.addEventListener('click', async () => {
  if (!consent.checked || starting || state?.recording) return;
  starting = true;
  updateControls();
  try {
    const [tab] =
      selectedTab === undefined
        ? await chrome.tabs.query({ active: true, currentWindow: true })
        : [await chrome.tabs.get(selectedTab)];
    if (tab?.id === undefined) throw new Error('Tab rapat tidak ditemukan.');
    displayStatus('Menyiapkan rekaman…');
    const settings = await loadSettings();
    const meeting = await createLiveMeeting(tab.title?.slice(0, 300) || 'Rapat dari ekstensi');
    await recordConsent(meeting.id);
    const ticket = await requestWsTicket(meeting.id);
    request?.abort();
    for (const segment of segments.values()) segment.remove();
    segments.clear();
    partial.textContent = citations.textContent = answer.textContent = '';
    el('answer-card').hidden = true;
    el('transcript-empty').hidden = false;
    await send({
      type: 'START_CAPTURE',
      tabId: tab.id,
      meetingId: meeting.id,
      ticket: ticket.ticket,
      wsUrl: wsUrlWithTicket(ticket),
      includeMic: settings.includeMic,
    });
    consent.checked = false;
    selectedTab = undefined;
    await chrome.storage.session.remove('detected');
  } catch (error) {
    displayStatus(error instanceof Error ? error.message : 'Rekaman gagal dimulai.', true);
  } finally {
    starting = false;
    await refresh();
  }
});

async function changeCapture(
  button: HTMLButtonElement,
  type: 'STOP_CAPTURE' | 'PAUSE_CAPTURE' | 'RESUME_CAPTURE',
) {
  button.disabled = true;
  try {
    await send({ type });
    if (type === 'STOP_CAPTURE') displayStatus('Rekaman selesai. Catatan tersedia di ruang kerja.');
    else displayStatus(type === 'PAUSE_CAPTURE' ? 'Rekaman dijeda.' : 'Rekaman dilanjutkan.');
  } catch (error) {
    displayStatus(error instanceof Error ? error.message : 'Tindakan gagal.', true);
  } finally {
    button.disabled = false;
    await refresh();
  }
}

pause.addEventListener(
  'click',
  () => void changeCapture(pause, state?.paused ? 'RESUME_CAPTURE' : 'PAUSE_CAPTURE'),
);
stop.addEventListener('click', () => void changeCapture(stop, 'STOP_CAPTURE'));
el('open-options').addEventListener('click', () => void chrome.runtime.openOptionsPage());
el('detected-record').addEventListener('click', async () => {
  if (!detected) return;
  selectedTab = detected.tabId;
  consent.checked = false;
  displayStatus(`Tab rapat dipilih dari ${detected.domain}.`);
  await chrome.storage.session.remove('detected');
  consent.focus();
});
el('detected-dismiss').addEventListener(
  'click',
  () => void chrome.storage.session.remove('detected'),
);
el('detected-never').addEventListener('click', async () => {
  if (!detected) return;
  const { domain, tabId } = detected;
  const settings = await loadSettings();
  await saveSettings({ neverAskDomains: [...new Set([...settings.neverAskDomains, domain])] });
  await chrome.storage.session.remove('detected');
  await chrome.action.setBadgeText({ tabId, text: '' }).catch(() => undefined);
});

function appendSegment(start: number, text: string) {
  const follow = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 40;
  const row = document.createElement('p');
  row.className = 'seg';
  row.tabIndex = -1;
  const time = document.createElement('time');
  time.className = 'ts';
  time.textContent = formatTime(start);
  row.append(time, document.createTextNode(text));
  transcript.insertBefore(row, partial);
  el('transcript-empty').hidden = true;
  segments.set(start, row);
  if (follow) transcript.scrollTop = transcript.scrollHeight;
}

chrome.runtime.onMessage.addListener((message: ExtMessage, sender) => {
  if (sender.url !== chrome.runtime.getURL('offscreen.html')) return;
  if (!('target' in message) || message.target !== 'sidepanel') return;
  if (message.type === 'WS_EVENT') {
    const event = message.event;
    if (event.type === 'ready')
      displayStatus('Terhubung. Transkrip akan muncul saat peserta berbicara.');
    else if (event.type === 'partial') partial.textContent = event.text;
    else if (event.type === 'final') {
      partial.textContent = '';
      appendSegment(event.start_ms, event.text);
    } else if (event.type === 'warning' || event.type === 'error')
      displayStatus(
        event.type === 'error' ? event.message || event.code : event.code,
        event.type === 'error',
      );
  } else if (message.type === 'CAPTURE_STATUS') {
    if (message.status === 'stopped') {
      partial.textContent = '';
      void refresh();
    }
    if (message.detail) displayStatus(message.detail, message.status.startsWith('ws_'));
  }
});
chrome.storage.session.onChanged.addListener(() => void refresh());

function renderCitations(items: Citation[]): void {
  citations.textContent = '';
  for (const item of items) {
    const source = item.filename
      ? item.filename + (item.page ? ` · hlm. ${item.page}` : '')
      : 'Transkrip';
    const line = `[${item.ref}] ${source}${item.start_ms == null ? '' : ' · ' + formatTime(item.start_ms)}`;
    if (item.quote) {
      const detail = document.createElement('details');
      const heading = document.createElement('summary');
      const quote = document.createElement('blockquote');
      heading.textContent = line;
      quote.textContent = item.quote;
      detail.append(heading, quote);
      citations.append(detail);
    } else {
      const segment = item.start_ms == null ? undefined : segments.get(item.start_ms);
      if (segment) {
        const link = document.createElement('button');
        link.type = 'button';
        link.textContent = line;
        link.addEventListener('click', () => {
          transcript.querySelector('[data-selected]')?.removeAttribute('data-selected');
          segment.dataset.selected = 'true';
          segment.focus();
          segment.scrollIntoView({ block: 'nearest' });
        });
        citations.append(link);
      } else {
        const label = document.createElement('p');
        label.textContent = line;
        citations.append(label);
      }
    }
  }
}

el<HTMLFormElement>('ask-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const text = question.value.trim();
  const meeting = state?.meetingId;
  if (!meeting || !text || asking) return;
  request = new AbortController();
  asking = true;
  let hasAnswer = false;
  updateControls();
  el('answer-card').hidden = false;
  answer.textContent = 'Mencari kutipan…';
  citations.textContent = '';
  try {
    await askMeeting(
      meeting,
      text,
      {
        onToken: (token) => {
          if (!hasAnswer) answer.textContent = '';
          answer.textContent += token;
          hasAnswer = true;
        },
        onCitations: renderCitations,
        onDone: () => undefined,
        onError: (message) => {
          answer.textContent = message;
          hasAnswer = true;
        },
      },
      request.signal,
      state?.recording ? 'live' : 'post',
    );
    if (!hasAnswer) answer.textContent = 'Belum ada jawaban. Coba bertanya lagi.';
  } catch (error) {
    if (!request.signal.aborted)
      answer.textContent = error instanceof Error ? error.message : 'Pertanyaan gagal dikirim.';
  } finally {
    asking = false;
    request = undefined;
    updateControls();
  }
});

void refresh().catch(() => displayStatus('Status rekaman gagal dimuat.', true));
