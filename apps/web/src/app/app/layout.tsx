'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { isUnauthorized } from '@/lib/errors';
import type { User } from '@/lib/types';
import { Logo, ThemeToggle } from '@/components/chrome';
import { Alert, ErrorState, Spinner } from '@/components/ui';

const NAV = [
  { href: '/app', label: 'Dashboard' },
  { href: '/app/new', label: 'Upload' },
  { href: '/app/live', label: 'Rekam langsung' },
  { href: '/app/private', label: 'Mode Privat' },
  { href: '/app/kb', label: 'Knowledge base' },
  { href: '/app/usage', label: 'Pemakaian & paket' },
  { href: '/app/settings', label: 'Pengaturan' },
];


const BOTTOM_NAV = [
  { href: '/app', label: 'Rapat', icon: (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2Z" /><path d="M8 9h8M8 13h5" />
    </svg>) },
  { href: '/app/live', label: 'Rekam', icon: (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="3.5" fill="currentColor" stroke="none" />
    </svg>) },
  { href: '/app/new', label: 'Upload', icon: (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M12 16V4m0 0 4 4m-4-4L8 8" /><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
    </svg>) },
  { href: '/app/private', label: 'Privat', icon: (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </svg>) },
  { href: '/app/settings', label: 'Pengaturan', icon: (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <circle cx="12" cy="12" r="3" /><path d="M12 2v3m0 14v3M2 12h3m14 0h3M4.9 4.9l2.2 2.2m9.8 9.8 2.2 2.2m0-14.2-2.2 2.2M7.1 16.9l-2.2 2.2" />
    </svg>) },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ['me'], queryFn: () => apiFetch<User>('/me') });
  // Mode Privat harus bisa dipakai tanpa login: data tetap di perangkat.
  const isPrivate = pathname.startsWith('/app/private');
  const unauthenticated = me.isError && isUnauthorized(me.error);

  React.useEffect(() => {
    if (unauthenticated && !isPrivate) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [unauthenticated, isPrivate, pathname, router]);

  async function logout() {
    try { await apiFetch('/auth/logout', { method: 'POST', body: {} }); } catch { /* tetap keluar */ }
    qc.clear();
    router.replace('/');
  }

  if (me.isPending) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10">
        <Spinner label="Memuat Recaps…" />
      </div>
    );
  }
  if (me.isError && !unauthenticated) {
    return (
      <div className="mx-auto w-full max-w-2xl px-4 py-10">
        <ErrorState error={me.error} onRetry={() => me.refetch()} />
      </div>
    );
  }
  if (unauthenticated && !isPrivate) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10">
        <Spinner label="Mengarahkan ke halaman masuk…" />
      </div>
    );
  }

  const user = me.data;
  return (
    <div className="flex min-h-screen flex-col">
      <header className="no-print sticky top-0 z-40 border-b border-zinc-200 bg-white/90 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/90">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 pb-3 pt-[calc(0.75rem+env(safe-area-inset-top))] sm:px-6">
          <Logo />
          <nav aria-label="Aplikasi" className="order-3 hidden w-full flex-wrap gap-1 text-sm lg:order-2 lg:flex lg:w-auto lg:flex-1">
            {NAV.map((item) => {
              const active = item.href === '/app' ? pathname === '/app' : pathname.startsWith(item.href);
              return (
                <Link key={item.href} href={item.href} aria-current={active ? 'page' : undefined}
                  className={`inline-flex min-h-11 items-center rounded-lg px-3 py-1.5 transition-colors focus-visible:outline-2 focus-visible:outline-teal-600 ${active ? 'bg-teal-50 font-medium text-teal-900 dark:bg-teal-950 dark:text-teal-100' : 'hover:bg-zinc-100 dark:hover:bg-zinc-800'}`}>
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="order-2 ml-auto flex items-center gap-2 lg:order-3 lg:ml-0">
            <ThemeToggle />
            {user ? (
              <>
                <span className="hidden items-center gap-2 text-sm sm:flex" title={user.email}>
                  <span aria-hidden className="flex h-8 w-8 items-center justify-center rounded-full bg-teal-700 font-medium text-white">
                    {user.email.slice(0, 1).toUpperCase()}
                  </span>
                  <span className="max-w-[160px] truncate">{user.email}</span>
                </span>
                <button type="button" onClick={logout}
                  className="inline-flex min-h-11 items-center rounded-lg border border-zinc-300 px-3 py-1.5 text-sm transition-colors hover:bg-zinc-50 focus-visible:outline-2 focus-visible:outline-teal-600 dark:border-zinc-600 dark:hover:bg-zinc-800">
                  Keluar
                </button>
              </>
            ) : (
              <Link href="/login"
                className="inline-flex min-h-11 items-center rounded-lg bg-teal-700 px-4 py-1.5 text-sm font-medium text-white transition-colors hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600">
                Masuk
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-[calc(6rem+env(safe-area-inset-bottom))] pt-6 sm:px-6 sm:pt-8 lg:pb-8">
        {user && !user.email_verified ? (
          <div className="mb-6">
            <Alert kind="warn">
              Email kamu belum terverifikasi. Cek kotak masuk untuk tautan verifikasi agar akunmu aman
              dan pemulihan kata sandi bisa dipakai.
            </Alert>
          </div>
        ) : null}
        {unauthenticated && isPrivate ? (
          <div className="mb-6">
            <Alert kind="info">
              Kamu memakai mode Privat tanpa masuk. Audio dan transkrip tetap di perangkat ini.
              Fitur Cloud (upload, rekam langsung, knowledge base) butuh akun —{' '}
              <Link href="/login?next=/app/private" className="font-medium underline underline-offset-2">masuk</Link>{' '}
              atau <Link href="/register" className="font-medium underline underline-offset-2">buat akun gratis</Link>.
            </Alert>
          </div>
        ) : null}
        {children}
      </main>

      <footer className="no-print mx-auto hidden w-full max-w-6xl px-4 py-8 text-xs text-zinc-600 dark:text-zinc-400 sm:px-6 lg:block">
        <div className="flex flex-wrap gap-x-5 gap-y-1 border-t border-zinc-200 pt-4 dark:border-zinc-800">
          <Link href="/privacy" className="hover:underline">Privasi</Link>
          <Link href="/terms" className="hover:underline">Syarat Layanan</Link>
          <a href="mailto:halo@recaps.example" className="hover:underline">Kontak</a>
          <Link href="/status" className="hover:underline">Status</Link>
          <span>Jawaban AI bisa keliru. Periksa sitasi dan transkrip asli untuk hal penting.</span>
        </div>
      </footer>

      <nav aria-label="Navigasi bawah"
        className="no-print fixed inset-x-0 bottom-0 z-40 border-t border-zinc-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/95 lg:hidden">
        <ul className="mx-auto grid max-w-xl grid-cols-5">
          {BOTTOM_NAV.map((item) => {
            const active = item.href === '/app' ? pathname === '/app' : pathname.startsWith(item.href);
            return (
              <li key={item.href}>
                <Link href={item.href} aria-current={active ? 'page' : undefined}
                  className={`flex min-h-14 flex-col items-center justify-center gap-0.5 px-1 py-1.5 text-[11px] leading-tight transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-600 ${active ? 'font-semibold text-teal-800 dark:text-teal-200' : 'text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-50'}`}>
                  {item.icon}
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}
