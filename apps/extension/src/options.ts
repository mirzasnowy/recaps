/** Halaman opsi: tempel token, API base, izin mikrofon,
 * auto-start per domain, jangan tanya lagi per situs (brief 11.1/11.6). */
import { loadSettings, saveSettings, MEETING_DOMAINS } from './settings';

function el<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Elemen #${id} tidak ditemukan`);
  return node as T;
}

const tokenEl = el<HTMLInputElement>('token');
const apiBaseEl = el<HTMLInputElement>('api-base');
const includeMicEl = el<HTMLInputElement>('include-mic');
const autoStartEl = el<HTMLDivElement>('auto-start-domains');
const neverAskEl = el<HTMLDivElement>('never-ask-list');

async function render(): Promise<void> {
  const settings = await loadSettings();
  tokenEl.value = settings.token;
  apiBaseEl.value = settings.apiBase;
  includeMicEl.checked = settings.includeMic;

  autoStartEl.textContent = '';
  for (const domain of MEETING_DOMAINS) {
    const label = document.createElement('label');
    const box = document.createElement('input');
    box.type = 'checkbox';
    box.value = domain;
    box.checked = settings.autoStartDomains.includes(domain);
    box.dataset.role = 'auto-start';
    label.append(box, document.createTextNode(` ${domain}`));
    autoStartEl.append(label);
  }

  neverAskEl.textContent =
    settings.neverAskDomains.length > 0 ? settings.neverAskDomains.join(', ') : 'Tidak ada.';
}

el<HTMLButtonElement>('save').addEventListener('click', () => {
  void (async () => {
    const autoStartDomains = [
      ...autoStartEl.querySelectorAll<HTMLInputElement>('input[data-role="auto-start"]:checked'),
    ].map((b) => b.value);
    await saveSettings({
      token: tokenEl.value.trim(),
      apiBase: apiBaseEl.value.trim().replace(/\/$/, ''),
      includeMic: includeMicEl.checked,
      autoStartDomains,
    });
    el<HTMLSpanElement>('save-status').textContent = 'Tersimpan.';
  })();
});

/** Izin mikrofon tidak bisa diminta dari dokumen offscreen; minta di
 * halaman opsi (tab biasa) sekali, setelah itu berlaku untuk extension. */
el<HTMLButtonElement>('mic-permission').addEventListener('click', () => {
  void (async () => {
    const status = el<HTMLSpanElement>('mic-status');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      for (const track of stream.getTracks()) track.stop();
      status.textContent = 'Izin mikrofon diberikan.';
    } catch {
      status.textContent = 'Izin mikrofon ditolak. Rekaman hanya memakai audio tab.';
    }
  })();
});

el<HTMLButtonElement>('never-ask-clear').addEventListener('click', () => {
  void (async () => {
    await saveSettings({ neverAskDomains: [] });
    await render();
  })();
});

void render();
