/** Service worker: atur state, deteksi rapat, buat dokumen offscreen,
 * ambil stream ID tab (brief 11.1, 11.3, 11.4).
 * Jangan simpan state penting di variabel: Chrome bisa mematikan
 * service worker setelah ~30 detik tanpa aktivitas. */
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
    paused: false,
  });
  const begin: ExtMessage = {
    target: 'offscreen',
    type: 'BEGIN',
    streamId,
    meetingId: msg.meetingId,
    ticket: msg.ticket,
    wsUrl: msg.wsUrl,
    includeMic: msg.includeMic,
  };
  try {
    await chrome.action.setBadgeText({ tabId: msg.tabId, text: 'REC' });
    await chrome.action.setBadgeBackgroundColor({ tabId: msg.tabId, color: '#c0392b' });
    const result = await chrome.runtime.sendMessage(begin);
    if (!result?.ok) throw new Error(result?.error ?? 'Gagal mengakses audio tab.');
  } catch (error) {
    await clearCapture(msg.meetingId);
    throw error;
  }
}

async function stopCapture(): Promise<void> {
  const current = await getRecordingState();
  if (!current.recording || !current.meetingId) return;
  const end: ExtMessage = { target: 'offscreen', type: 'END' };
  try {
    await chrome.runtime.sendMessage(end);
  } catch {
    /* dokumen offscreen mungkin sudah tidak ada */
  }
  await clearCapture(current.meetingId);
}

async function clearCapture(meetingId: string): Promise<void> {
  const current = await getRecordingState();
  if (!current.recording || current.meetingId !== meetingId) return;
  if (current.tabId !== null) {
    await chrome.action.setBadgeText({ tabId: current.tabId, text: '' }).catch(() => undefined);
  }
  await setRecordingState({
    recording: false,
    tabId: null,
    meetingId: current.meetingId,
    startedAt: null,
    paused: false,
  });
}

let starting = false;
chrome.runtime.onMessage.addListener((msg: ExtMessage, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id) return false;
  if (msg.type === 'CAPTURE_ENDED' && sender.url === chrome.runtime.getURL('offscreen.html')) {
    clearCapture(msg.meetingId)
      .then(() => sendResponse({ ok: true }))
      .catch(() => sendResponse({ ok: false }));
    return true;
  }
  if (sender.url !== chrome.runtime.getURL('sidepanel.html')) return false;
  if (msg.type === 'START_CAPTURE') {
    if (starting) {
      sendResponse({ ok: false, error: 'Rekaman sedang disiapkan.' });
      return false;
    }
    starting = true;
    startCapture(msg)
      .then(() => sendResponse({ ok: true }))
      .catch((e: unknown) => sendResponse({ ok: false, error: String(e) }))
      .finally(() => {
        starting = false;
      });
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
    void (async () => {
      const current = await getRecordingState();
      if (!current.recording) throw new Error('Rekaman sudah berhenti.');
      await chrome.runtime.sendMessage(forward);
      const next = await getRecordingState();
      if (next.recording && current.meetingId === next.meetingId)
        await setRecordingState({ ...next, paused: msg.type === 'PAUSE_CAPTURE' });
      sendResponse({ ok: true });
    })().catch(() => sendResponse({ ok: false }));
    return true;
  }
  return false;
});

/** Meeting detection can prompt. Only the panel can start recording. */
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
