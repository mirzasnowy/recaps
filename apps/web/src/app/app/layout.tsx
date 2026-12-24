'use client';
import { Friend } from '@/components/Cast';
import { DeviceAIProvider } from '@/components/DeviceAI';
import React from 'react';
import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AudioLines,
  Library,
  Files,
  Upload,
  LockKeyhole,
  LogOut,
  ChartPie,
  Settings,
  Menu,
  X,
  ChevronRight,
} from 'lucide-react';
import { currentUser, apiFetch } from '@/lib/api';
import { isUnauthorized, messageForError } from '@/lib/errors';
import type { Usage } from '@/lib/types';
import { useOptions } from '@/components/Access';
import { WorkspaceControls } from '@/components/WorkspaceTools';
import { Logo, ThemeToggle } from '@/components/chrome';
import { Alert, ErrorState, Spinner } from '@/components/ui';

const navigation = [
  { href: '/app', name: 'Rapat saya', short: 'Rapat', icon: Library },
  { href: '/app/live', name: 'Rekam langsung', short: 'Rekam', icon: AudioLines },
  { href: '/app/new', name: 'Unggah rekaman', short: 'Unggah', icon: Upload },
  { href: '/app/kb', name: 'Referensi', short: 'Referensi', icon: Files },
  { href: '/app/private', name: 'Mode Privat', short: 'Privat', icon: LockKeyhole },
  { href: '/app/usage', name: 'Pemakaian & paket', icon: ChartPie },
  { href: '/app/settings', name: 'Pengaturan', icon: Settings },
];
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <React.Suspense fallback={null}>
      <Workspace>{children}</Workspace>
    </React.Suspense>
  );
}

function Workspace({ children }: { children: React.ReactNode }) {
  const path = usePathname(),
    router = useRouter(),
    qc = useQueryClient();
  const options = useOptions();
  const [focus, setFocus] = React.useState(false);
  const params = useSearchParams();
  const tab = params.get('tab');
  const local =
    path === '/app/private' ||
    (path === '/app/settings' && (tab === 'ai' || tab === 'cloud')) ||
    path === '/app';
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser, retry: false, networkMode: 'always' });
  const usage = useQuery({
    queryKey: ['usage'],
    queryFn: () => apiFetch<Usage>('/usage'),
    enabled: !!me.data && !me.isError,
  });
  const [signing, setSigning] = React.useState(false);
  const [error, setError] = React.useState('');
  const menu = React.useRef<HTMLDialogElement>(null);
  const unauthorized = me.isError && isUnauthorized(me.error);
  const current = navigation.find((n) => n.href === path);
  React.useEffect(() => {
    menu.current?.close();
    document.title = (current?.name || 'Detail rapat') + ' · Recaps';
    if (unauthorized && !local)
      router.replace('/login?next=' + encodeURIComponent(path + window.location.search));
  }, [unauthorized, local, path, current, router]);
  async function logout() {
    setSigning(true);
    try {
      await apiFetch('/auth/logout', { method: 'POST', body: {} });
      qc.clear();
      window.location.replace('/');
    } catch (e) {
      setError(messageForError(e));
      setSigning(false);
      menu.current?.close();
    }
  }
  if (!local && (me.isPending || unauthorized))
    return (
      <div className="load-page">
        <Spinner label={unauthorized ? 'Membuka halaman masuk…' : 'Memuat Recaps…'} />
      </div>
    );
  if (!local && me.isError)
    return (
      <div className="load-page stack">
        <Logo />
        <ErrorState error={me.error} onRetry={() => me.refetch()} />
        <Link href="/app/private" className="button secondary">
          Buka mode Privat
        </Link>
      </div>
    );
  const user = me.isError ? undefined : me.data,
    u = usage.data;
  const isSample = options.data?.preview && user?.email.endsWith('@recaps.invalid');
  const links = user
    ? navigation.map((n) =>
        n.href === '/app/live'
          ? { ...n, name: 'Rekam di cloud' }
          : n.href === '/app/new'
            ? { ...n, name: 'Unggah ke cloud' }
            : n,
      )
    : [
        navigation[0],
        { ...navigation[1], href: '/app/private?start=record' },
        { ...navigation[2], href: '/app/private?start=file', name: 'Buka rekaman', short: 'Buka' },
        navigation[4],
        { href: '/app/settings?tab=ai', name: 'Atur AI', short: 'Atur AI', icon: Settings },
      ];
  const activeHref =
    !user && path === '/app/settings'
      ? '/app/settings?tab=ai'
      : !user && path === '/app/private' && ['record', 'file'].includes(params.get('start') || '')
        ? path + '?start=' + params.get('start')
        : current?.href || '/app';
  const sidebar = (
    <>
      <div className="spread">
        <Logo />
        <button
          className="icon-button mobile-only"
          onClick={() => menu.current?.close()}
          aria-label="Tutup menu"
        >
          <X />
        </button>
      </div>
      <nav aria-label="Ruang kerja">
        {links.map(({ href, name, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            aria-current={activeHref === href ? 'page' : undefined}
            onClick={() => menu.current?.close()}
          >
            <Icon />
            {name}
          </Link>
        ))}
      </nav>
      <div className="rail-base">
        <div className="rail-play" aria-hidden="true">
          <Friend index={1} size={60} />
          <span className="play-ball" />
          <Friend index={2} size={60} />
        </div>
        {user && u && (
          <Link href="/app/usage" className="balance">
            <span className="spread">
              <strong>{u.plan === 'plus' ? 'Plus' : 'Gratis'}</strong>
              <ChevronRight size={16} />
            </span>
            <progress
              max={u.minutes_limit || 1}
              value={Math.min(u.minutes_used, u.minutes_limit)}
              aria-label="Pemakaian menit"
            />
            <span>
              {Math.round(u.minutes_used)} dari {u.minutes_limit} menit
            </span>
          </Link>
        )}
        {user ? (
          <div className="account">
            <span>{user.email[0].toUpperCase()}</span>
            <span title={user.email}>{isSample ? 'Ruang contoh' : user.email}</span>
            <button className="icon-button" aria-label="Keluar" onClick={logout} disabled={signing}>
              <LogOut />
            </button>
          </div>
        ) : (
          <Link href="/login?next=/app" className="button secondary">
            Masuk
          </Link>
        )}
      </div>
    </>
  );
  return (
    <div className="workspace" data-focus={focus} data-page={current?.href || 'meeting'}>
      <aside className="rail no-print">{sidebar}</aside>
      <dialog
        ref={menu}
        className="drawer"
        aria-label="Menu aplikasi"
        onClick={(e) => {
          if (e.target === menu.current) menu.current.close();
        }}
      >
        <div className="rail">{sidebar}</div>
      </dialog>
      <div className="sheet">
        <div className="topline no-print">
          <button
            className="icon-button mobile-only"
            aria-label="Buka menu"
            onClick={() => menu.current?.showModal()}
          >
            <Menu />
          </button>
          <span className="row">
            {current ? (
              <>
                <span className="crumb-home">Ruang kerja</span>
                <ChevronRight className="crumb-home" size={15} />
                {current.name}
              </>
            ) : (
              <>
                <Link href="/app">Rapat saya</Link>
                <ChevronRight size={15} />
                Detail rapat
              </>
            )}
          </span>
          <div className="row">
            <Link
              href={user ? '/app/settings' : '/app/settings?tab=ai'}
              className="icon-button mobile-only"
              aria-label={user ? 'Pengaturan' : 'Atur AI'}
            >
              <Settings />
            </Link>
            <WorkspaceControls
              items={links}
              focus={focus}
              toggle={() => setFocus((v) => !v)}
              local={!user || path === '/app/private'}
            />
            <ThemeToggle />
          </div>
        </div>
        <DeviceAIProvider account={me.isPending ? undefined : user?.id || null}>
          <main key={path} id="konten" tabIndex={-1} className="desk">
            {error && <Alert kind="error">{error}</Alert>}
            {user && !user.email_verified && options.data?.mail && (
              <Alert kind="warn">Verifikasi emailmu melalui tautan yang kami kirim ke kotak masuk.</Alert>
            )}
            {children}
          </main>
        </DeviceAIProvider>
        <footer className="app-footer row no-print">
          <Link href="/privacy">Privasi</Link>
          <Link href="/terms">Syarat layanan</Link>
          <Link href="/status">Status sistem</Link>
        </footer>
      </div>
      <nav className="bottom no-print" aria-label="Navigasi bawah">
        {links
          .filter((n) => n.short)
          .map(({ icon: Icon, short, href }) => (
            <Link key={href} href={href} aria-current={activeHref === href ? 'page' : undefined}>
              <Icon />
              {short}
            </Link>
          ))}
      </nav>
    </div>
  );
}
