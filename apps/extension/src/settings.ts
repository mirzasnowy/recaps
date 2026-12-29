/** Pengaturan extension, disimpan di chrome.storage.local (bukan sync:
 * token tidak boleh terkirim ke akun Google pengguna — brief 11.5). */

export interface Settings {
  token: string;
  apiBase: string;
  includeMic: boolean;
  /** Domain yang tidak boleh ditanya lagi saat rapat terdeteksi. */
  neverAskDomains: string[];
}

const DEFAULT_API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined) ?? 'https://api.recaps.example';

export const DEFAULT_SETTINGS: Settings = {
  token: '',
  apiBase: DEFAULT_API_BASE,
  includeMic: true,
  neverAskDomains: [],
};

export function validateApiBase(value: string): string {
  try {
    const url = new URL(value.trim());
    const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
    if (
      (url.protocol === 'https:' || (url.protocol === 'http:' && loopback)) &&
      !url.username &&
      !url.password &&
      !url.search &&
      !url.hash
    )
      return url.href.replace(/\/$/, '');
  } catch {
    // Report invalid addresses without echoing potentially sensitive input.
  }
  throw new Error('Gunakan alamat HTTPS, atau HTTP pada komputer ini untuk pengembangan.');
}

export async function loadSettings(): Promise<Settings> {
  const raw = await chrome.storage.local.get('settings');
  const saved = (raw.settings ?? {}) as Partial<Settings>;
  return { ...DEFAULT_SETTINGS, ...saved };
}

export async function saveSettings(patch: Partial<Settings>): Promise<Settings> {
  const next = { ...(await loadSettings()), ...patch };
  await chrome.storage.local.set({ settings: next });
  return next;
}

/** Cocokkan hostname tab ke domain rapat yang dikenal, atau null. */
export function meetingDomainForUrl(url: string | undefined): string | null {
  if (!url) return null;
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  const host = parsed.hostname;
  if (host === 'meet.google.com') return 'meet.google.com';
  if ((host === 'zoom.us' || host.endsWith('.zoom.us')) && parsed.pathname.startsWith('/wc'))
    return 'zoom.us';
  if (host === 'teams.microsoft.com') return 'teams.microsoft.com';
  if (host === 'teams.live.com') return 'teams.live.com';
  return null;
}
