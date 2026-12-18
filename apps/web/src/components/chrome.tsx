'use client';

import React from 'react';
import Link from 'next/link';

export function ThemeToggle() {
  const [dark, setDark] = React.useState<boolean | null>(null);
  React.useEffect(() => {
    setDark(document.documentElement.classList.contains('dark'));
  }, []);
  function toggle() {
    const next = !document.documentElement.classList.contains('dark');
    document.documentElement.classList.toggle('dark', next);
    try { localStorage.setItem('recaps-theme', next ? 'dark' : 'light'); } catch { /* abaikan */ }
    setDark(next);
  }
  return (
    <button type="button" onClick={toggle}
      aria-label={dark ? 'Ganti ke tema terang' : 'Ganti ke tema gelap'}
      className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm transition-colors hover:bg-zinc-50 focus-visible:outline-2 focus-visible:outline-teal-600 dark:border-zinc-600 dark:hover:bg-zinc-800">
      {dark ? (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
          <circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
      ) : (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
        </svg>
      )}
      {dark === null ? 'Tema' : dark ? 'Terang' : 'Gelap'}
    </button>
  );
}

export function Logo() {
  return (
    <Link href="/" className="flex items-center gap-2 font-semibold focus-visible:outline-2 focus-visible:outline-teal-600">
      <svg width="28" height="28" viewBox="0 0 64 64" aria-hidden>
        <rect width="64" height="64" rx="14" fill="#0f766e" />
        <path d="M20 46V18l24 28V18" stroke="#fff" strokeWidth="6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      Recaps
    </Link>
  );
}

export function PublicHeader() {
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 pb-4 pt-[calc(1rem+env(safe-area-inset-top))] sm:px-6">
      <Logo />
      <nav aria-label="Utama" className="flex items-center gap-2 text-sm sm:gap-4">
        <Link href="/status" className="hidden hover:underline sm:inline">Status</Link>
        <Link href="/login" className="hover:underline">Masuk</Link>
        <Link href="/register"
          className="inline-flex min-h-11 items-center rounded-lg bg-teal-700 px-4 py-1.5 font-medium text-white transition-colors hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600">
          Coba gratis
        </Link>
        <ThemeToggle />
      </nav>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="mx-auto w-full max-w-6xl px-4 py-10 text-sm text-zinc-600 dark:text-zinc-400 sm:px-6">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-zinc-200 pt-6 dark:border-zinc-800">
        <span className="font-medium text-zinc-800 dark:text-zinc-100">Recaps</span>
        <Link href="/privacy" className="hover:underline">Privasi</Link>
        <Link href="/terms" className="hover:underline">Syarat Layanan</Link>
        <a href="mailto:halo@recaps.example" className="hover:underline">Kontak</a>
        <Link href="/status" className="hover:underline">Status</Link>
      </div>
      <p className="mt-4 text-xs">
        Recaps adalah proyek yang masih dikembangkan. Kami terbuka soal bagaimana datamu diproses.
      </p>
    </footer>
  );
}


export { ServiceWorkerRegister } from './pwa';
