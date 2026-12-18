/** Service worker: atur state, deteksi rapat, buat dokumen offscreen,
 * ambil stream ID tab (brief 11.1, 11.3, 11.4).
 * Jangan simpan state penting di variabel: Chrome bisa mematikan
 * service worker setelah ~30 detik tanpa aktivitas. */
import { createLiveMeeting, requestWsTicket, wsUrlWithTicket } from './api';
import {
  getRecordingState,
  setRecordingState,
  type DetectedMeeting,
  type ExtMessage,
} from './messages';
import { loadSettings, meetingDomainForUrl } from './settings';

chrome.sidePanel
  .setPanelBehavior({ openPanelOnActionClick: true })
  .catch((e) => console.error('setPanelBehavior gagal', e));

async function ensureOffscreen(): Promise<void> {
  if (await chrome.offscreen.hasDocument()) return;
  await chrome.offscreen.createDocument({
    url: 'offscreen.html',
    reasons: [chrome.offscreen.Reason.USER_MEDIA],
    justification: 'Menangkap audio tab untuk transkripsi rapat',
  });
}

async function startCapture(msg: Extract<ExtMessage, { type: 'START_CAPTURE' }>): Promise<void> {
  const current = await getRecordingState();
  if (current.recording) throw new Error('Sudah ada sesi rekaman berjalan.');
  await ensureOffscreen();
  const streamId = await new Promise<string>((resolve, reject) => {
    chrome.tabCapture.getMediaStreamId({ targetTabId: msg.tabId }, (id) => {
      const err = chrome.runtime.lastError;
      if (err || !id) reject(new Error(err?.message ?? 'getMediaStreamId gagal'));
      else resolve(id);
    });
  });
  await setRecordingState({
    recording: true,
    tabId: msg.tabId,
    meetingId: msg.meetingId,
    startedAt: Date.now(),
    autoStarted: msg.autoStarted ?? false,
    domain: msg.domain ?? null,
  });
  await chrome.action.setBadgeText({ tabId: msg.tabId, text: 'REC' });
  await chrome.action.setBadgeBackgroundColor({ tabId: msg.tabId, color: '#c0392b' });
  const begin: ExtMessage = {
    target: 'offscreen',
    type: 'BEGIN',
    streamId,
    meetingId: msg.meetingId,
    ticket: msg.ticket,
    wsUrl: msg.wsUrl,
    includeMic: msg.includeMic,
  };
  await chrome.runtime.sendMessage(begin);
}

async function stopCapture(): Promise<void> {
  const current = await getRecordingState();
  const end: ExtMessage = { target: 'offscreen', type: 'END' };
  try {
    await chrome.runtime.sendMessage(end);
  } catch {
    /* dokumen offscreen mungkin sudah tidak ada */
  }
  if (current.tabId !== null) {
    await chrome.action.setBadgeText({ tabId: current.tabId, text: '' }).catch(() => undefined);
  }
  await setRecordingState({
    recording: false,
    tabId: null,
    meetingId: current.meetingId,
    startedAt: null,
    autoStarted: false,
    domain: null,
  });
}

chrome.runtime.onMessage.addListener((msg: ExtMessage, _sender, sendResponse) => {
  if (msg.type === 'START_CAPTURE') {
    startCapture(msg)
      .then(() => sendResponse({ ok: true }))
      .catch((e: unknown) => sendResponse({ ok: false, error: String(e) }));
    return true; // respons asinkron
  }
  if (msg.type === 'STOP_CAPTURE') {
    stopCapture()
      .then(() => sendResponse({ ok: true }))
      .catch((e: unknown) => sendResponse({ ok: false, error: String(e) }));
    return true;
  }
  if (msg.type === 'PAUSE_CAPTURE' || msg.type === 'RESUME_CAPTURE') {
    const forward: ExtMessage = {
      target: 'offscreen',
      type: msg.type === 'PAUSE_CAPTURE' ? 'PAUSE' : 'RESUME',
    };
    chrome.runtime.sendMessage(forward).catch(() => undefined);
    sendResponse({ ok: true });
    return false;
  }
  return false;
});

/** Auto-start HANYA bila pengguna mengaktifkannya per domain di Opsi.
 * Banner rekaman di side panel tidak bisa disembunyikan (brief 11.4). */
async function maybeAutoStart(tabId: number, domain: string): Promise<void> {
  const settings = await loadSettings();
  if (!settings.autoStartDomains.includes(domain)) return;
  if (!settings.token) return;
  const current = await getRecordingState();
  if (current.recording) return;
  try {
    const meeting = await createLiveMeeting(`Rapat ${domain}`);
    const ticket = await requestWsTicket(meeting.id);
    await startCapture({
      type: 'START_CAPTURE',
      tabId,
      meetingId: meeting.id,
      ticket: ticket.ticket,
      wsUrl: wsUrlWithTicket(ticket),
      includeMic: settings.includeMic,
      autoStarted: true,
      domain,
    });
  } catch (e) {
    // tabCapture bisa menolak tanpa gestur pengguna; jangan paksa.
    // Badge REC? tetap tampil dan side panel menawarkan rekam manual.
    console.warn('Auto-start gagal, tawarkan rekam manual:', e);
  }
}

/** Deteksi rapat: badge REC? + simpan tabId di storage.session.
 * Side panel menampilkan toast persetujuan; extension tidak pernah
 * mulai merekam tanpa tindakan pengguna / opsi auto-start per domain. */
chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  const url = changeInfo.url ?? tab.url;
  const domain = meetingDomainForUrl(url);
  if (!domain || !url) return;
  void (async () => {
    const settings = await loadSettings();
    if (settings.neverAskDomains.includes(domain)) return;
    const current = await getRecordingState();
    if (current.recording && current.tabId === tabId) return;
    await chrome.action.setBadgeText({ tabId, text: 'REC?' });
    await chrome.action.setBadgeBackgroundColor({ tabId, color: '#7f8c8d' });
    const detected: DetectedMeeting = { tabId, domain, url, detectedAt: Date.now() };
    await chrome.storage.session.set({ detected });
    await maybeAutoStart(tabId, domain);
  })();
});

/** Tab rapat ditutup saat merekam: hentikan sesi dengan rapi. */
chrome.tabs.onRemoved.addListener((tabId) => {
  void (async () => {
    const current = await getRecordingState();
    if (current.recording && current.tabId === tabId) await stopCapture();
    const raw = await chrome.storage.session.get('detected');
    const detected = raw.detected as DetectedMeeting | undefined;
    if (detected?.tabId === tabId) await chrome.storage.session.remove('detected');
  })();
});
