import './screen.css';
import { loadSettings, saveSettings, validateApiBase } from './settings';

function el<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Elemen #${id} tidak ditemukan`);
  return node as T;
}

const tokenEl = el<HTMLInputElement>('token');
const apiBaseEl = el<HTMLInputElement>('api-base');
const includeMicEl = el<HTMLInputElement>('include-mic');
const neverAskEl = el<HTMLDivElement>('never-ask-list');
const saveButton = el<HTMLButtonElement>('save');
const saveStatus = el<HTMLSpanElement>('save-status');
const clearButton = el<HTMLButtonElement>('never-ask-clear');

async function render(): Promise<void> {
  const settings = await loadSettings();
  tokenEl.value = settings.token;
  apiBaseEl.value = settings.apiBase;
  includeMicEl.checked = settings.includeMic;
  renderReminders(settings.neverAskDomains);
}

function renderReminders(domains: string[]): void {
  neverAskEl.textContent = domains.length ? domains.join(', ') : 'Tidak ada situs yang dibisukan.';
  clearButton.disabled = !domains.length;
}

function displayError(error: unknown): void {
  saveStatus.dataset.kind = 'error';
  saveStatus.textContent = error instanceof Error ? error.message : 'Perubahan gagal disimpan.';
}

el<HTMLFormElement>('settings-form').addEventListener('submit', (event) => {
  event.preventDefault();
  if (saveButton.disabled) return;
  saveButton.disabled = true;
  saveStatus.textContent = '';
  void (async () => {
    const apiBase = validateApiBase(apiBaseEl.value);
    const previous = await loadSettings();
    const token = tokenEl.value.trim();
    if (apiBase !== previous.apiBase.replace(/\/$/, '') && token && token === previous.token) {
      throw new Error(
        'Masukkan token dari server baru, atau kosongkan token sebelum mengganti alamat.',
      );
    }
    if (
      token &&
      !(await chrome.permissions.contains({ origins: [`${new URL(apiBase).origin}/*`] }))
    ) {
      throw new Error('Alamat API ini perlu ditambahkan ke izin host saat ekstensi dibangun.');
    }
    await saveSettings({
      token,
      apiBase,
      includeMic: includeMicEl.checked,
    });
    apiBaseEl.value = apiBase;
    delete saveStatus.dataset.kind;
    saveStatus.textContent = 'Pengaturan tersimpan.';
  })()
    .catch(displayError)
    .finally(() => {
      saveButton.disabled = false;
    });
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

clearButton.addEventListener('click', () => {
  void saveSettings({ neverAskDomains: [] })
    .then((settings) => renderReminders(settings.neverAskDomains))
    .catch(displayError);
});

void render().catch(displayError);
