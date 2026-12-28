'use client';

import { useSyncExternalStore } from 'react';

export const verificationPage = '/verify-email';
const storageKey = 'recaps-email-pending';
const sameTabEvent = 'recaps-email-state-changed';

function snapshot() {
  const cookie = document.cookie.split(';').some((part) => part.trim() === 'recaps_email_pending=1');
  try {
    return cookie || localStorage.getItem(storageKey) === '1';
  } catch {
    return cookie;
  }
}

function subscribe(onChange: () => void) {
  window.addEventListener('storage', onChange);
  window.addEventListener(sameTabEvent, onChange);
  return () => {
    window.removeEventListener('storage', onChange);
    window.removeEventListener(sameTabEvent, onChange);
  };
}

export function useWaitingForEmail() {
  return useSyncExternalStore(subscribe, snapshot, () => false);
}

export function rememberEmailWait(waiting: boolean) {
  try {
    if (waiting) localStorage.setItem(storageKey, '1');
    else localStorage.removeItem(storageKey);
  } catch {
    // The API also sends a non-sensitive cookie for this browser.
  }
  window.dispatchEvent(new Event(sameTabEvent));
}
