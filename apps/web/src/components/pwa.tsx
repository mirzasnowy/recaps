'use client';

import React from 'react';

/* ------------------------------------------------------------------ */
/* Install prompt (beforeinstallprompt + instruksi manual iOS)         */
/* ------------------------------------------------------------------ */

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

const DISMISS_KEY = 'recaps-install-dismissed-at';
const DISMISS_COOLDOWN_MS = 14 * 24 * 60 * 60 * 1000;

let deferredPrompt: BeforeInstallPromptEvent | null = null;
const listeners = new Set<() => void>();
function emitInstallChange() {
  listeners.forEach((fn) => fn());
}

if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e as BeforeInstallPromptEvent;
    emitInstallChange();
  });
  window.addEventListener('appinstalled', () => {
    deferredPrompt = null;
    emitInstallChange();
  });
}

function isStandalone(): boolean {
  if (typeof window === 'undefined') return false;
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    (window.navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

function isIosSafari(): boolean {
  if (typeof window === 'undefined') return false;
  const ua = window.navigator.userAgent;
  const ios =
    /iphone|ipad|ipod/i.test(ua) ||
    (window.navigator.platform === 'MacIntel' && window.navigator.maxTouchPoints > 1);
  const safari = /safari/i.test(ua) && !/crios|fxios|edgios/i.test(ua);
  return ios && safari;
}

function recentlyDismissed(): boolean {
  try {
    const at = Number(localStorage.getItem(DISMISS_KEY) || 0);
    return at > 0 && Date.now() - at < DISMISS_COOLDOWN_MS;
  } catch {
    return false;
  }
}

export function useInstallState() {
  const [, force] = React.useReducer((n: number) => n + 1, 0);
  const [dismissed, setDismissed] = React.useState(true);
  React.useEffect(() => {
    setDismissed(recentlyDismissed());
    listeners.add(force);
    return () => {
      listeners.delete(force);
    };
  }, []);
  const installed = isStandalone();
  const canPrompt = !!deferredPrompt && !installed;
  const showIosHelp = !installed && !canPrompt && isIosSafari();
  return {
    installed,
    canPrompt,
    showIosHelp,
    dismissed,
    async install() {
      if (!deferredPrompt) return;
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice.catch(() => null);
      if (choice?.outcome === 'accepted') deferredPrompt = null;
      emitInstallChange();
    },
    dismiss() {
      try {
        localStorage.setItem(DISMISS_KEY, String(Date.now()));
      } catch {
        /* abaikan */
      }
      setDismissed(true);
    },
  };
}

/**
 * Kartu ajakan install. `variant="card"` untuk dashboard/pengaturan,
 * `variant="inline"` untuk landing. Tidak tampil bila sudah terinstall,
 * baru ditutup (cooldown 14 hari), atau browser tidak mendukung.
 */
export function InstallPrompt({ variant = 'card' }: { variant?: 'card' | 'inline' }) {
  const { installed, canPrompt, showIosHelp, dismissed, install, dismiss } = useInstallState();
  if (installed || dismissed || (!canPrompt && !showIosHelp)) return null;

  const body = canPrompt ? (
    <>
      <p className="font-medium">Pasang Recaps</p>
      <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
        Buka Recaps dari layar utama, rekam dan tanya lebih cepat, dan mode Privat tetap bisa dipakai
        saat offline.
      </p>
    </>
  ) : (
    <>
      <p className="font-medium">Pasang Recaps</p>
      <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
        Di iPhone/iPad: ketuk tombol <strong>Bagikan</strong> di Safari, lalu pilih{' '}
        <strong>Tambah ke Layar Utama</strong>.
      </p>
    </>
  );

  return (
    <div className={'panel spread install ' + variant}>
      <div className="max-w-lg">{body}</div>
      <div className="row">
        {canPrompt && (
          <button type="button" onClick={install} className="button primary">
            Pasang aplikasi
          </button>
        )}
        <button type="button" onClick={dismiss} className="button secondary">
          Nanti saja
        </button>
      </div>
    </div>
  );
}
export function ServiceWorkerRegister() {
  const reloadRequested = React.useRef(false);
  const [waiting, setWaiting] = React.useState<ServiceWorker | null>(null);
  const [dismissed, setDismissed] = React.useState(false);

  React.useEffect(() => {
    if (!('serviceWorker' in navigator)) return;
    if (process.env.NODE_ENV !== 'production') {
      navigator.serviceWorker
        .getRegistrations()
        .then((regs) => Promise.all(regs.map((r) => r.unregister())))
        .then(() => caches.keys())
        .then((keys) => Promise.all(keys.filter((k) => k.startsWith('recaps-')).map((k) => caches.delete(k))))
        .catch(() => undefined);
      return;
    }
    let registration: ServiceWorkerRegistration | null = null;
    let reloading = false;
    let controlled = !!navigator.serviceWorker.controller;

    const onControllerChange = () => {
      // The first install claims this tab. Keep the current demo and scroll position.
      if (!controlled) {
        controlled = true;
        return;
      }
      if ((location.pathname === '/app/private' && !reloadRequested.current) ||
          document.documentElement.dataset.privateTranscribing) {
        reloadRequested.current = false;
        setWaiting(null);
        return;
      }
      if (reloading) return;
      reloading = true;
      window.location.reload();
    };
    navigator.serviceWorker.addEventListener('controllerchange', onControllerChange);

    navigator.serviceWorker
      .register('/sw.js')
      .then((reg) => {
        registration = reg;
        if (reg.waiting && navigator.serviceWorker.controller) setWaiting(reg.waiting);
        reg.addEventListener('updatefound', () => {
          const installing = reg.installing;
          if (!installing) return;
          installing.addEventListener('statechange', () => {
            if (installing.state === 'installed' && navigator.serviceWorker.controller) {
              setWaiting(installing);
            }
          });
        });
      })
      .catch(() => {
        /* PWA opsional; aplikasi tetap jalan tanpa SW */
      });

    const checkForUpdate = () => {
      registration?.update().catch(() => undefined);
    };
    const interval = setInterval(checkForUpdate, 60 * 60 * 1000);
    const onVisible = () => {
      if (document.visibilityState === 'visible') checkForUpdate();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      clearInterval(interval);
      document.removeEventListener('visibilitychange', onVisible);
      navigator.serviceWorker.removeEventListener('controllerchange', onControllerChange);
    };
  }, []);

  if (!waiting || dismissed) return null;
  return (
    <div
      role="status"
      className="no-print fixed inset-x-4 bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-50 mx-auto flex max-w-md flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-200 bg-white p-4 shadow-lg dark:border-zinc-700 dark:bg-zinc-900 lg:bottom-6"
    >
      <p className="text-sm">
        <span className="font-medium">Versi baru tersedia.</span> Muat ulang untuk memakai Recaps
        terbaru.
      </p>
      <div className="flex shrink-0 gap-2">
        <button
          type="button"
          onClick={() => {
            if (document.documentElement.dataset.privateTranscribing) {
              setDismissed(true);
              return;
            }
            reloadRequested.current = true;
            waiting.postMessage({ type: 'SKIP_WAITING' });
          }}
          className="button primary"
        >
          Muat ulang
        </button>
        <button
          type="button"
          onClick={() => setDismissed(true)}
          aria-label="Tutup pemberitahuan versi baru"
          className="button secondary"
        >
          Nanti
        </button>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Indikator online/offline                                            */
/* ------------------------------------------------------------------ */

export function OnlineIndicator() {
  const [online, setOnline] = React.useState(true);
  React.useEffect(() => {
    setOnline(navigator.onLine);
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
    };
  }, []);
  if (online) return null;
  return (
    <p
      role="status"
      className="no-print bg-amber-100 px-4 py-2 text-center text-sm text-amber-950 dark:bg-amber-950 dark:text-amber-100"
    >
      Kamu sedang offline. Fitur Cloud menunggu koneksi;{' '}
      <a href="/app/private" className="font-medium underline underline-offset-2">
        mode Privat
      </a>{' '}
      tetap bisa dipakai.
    </p>
  );
}
