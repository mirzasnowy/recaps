'use client';
import React from 'react';
import Link from 'next/link';
import { ArrowLeft, ArrowRight, Moon, Sun, Menu, X } from 'lucide-react';
import { EntryScene, type EntryPose } from './EntryScene';
import { Face } from './Cast';
export { Face as Mark } from './Cast';
export { ServiceWorkerRegister } from './pwa';

export function Logo() {
  return (
    <Link className="wordmark" href="/">
      <Face size={39} />
      Recaps
    </Link>
  );
}

export function ThemeToggle() {
  const [dark, setDark] = React.useState(true);
  React.useEffect(() => {
    const sync = () => {
      const on = document.documentElement.classList.contains('dark');
      setDark(on);
      document
        .querySelector('meta[name="theme-color"]')
        ?.setAttribute('content', on ? '#191919' : '#fafafa');
    };
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    return () => observer.disconnect();
  }, []);
  return (
    <button
      type="button"
      className="icon-button theme-toggle"
      aria-label="Tema gelap"
      title={dark ? 'Pakai tema terang' : 'Pakai tema gelap'}
      aria-pressed={dark}
      onClick={() => {
        const next = document.documentElement.classList.toggle('dark');
        try {
          localStorage.setItem('recaps-theme', next ? 'dark' : 'light');
        } catch {}
      }}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  );
}

export function PublicHeader() {
  const [open, setOpen] = React.useState(false);
  const [stuck, setStuck] = React.useState(false);
  const menu = React.useRef<HTMLButtonElement>(null);
  React.useEffect(() => {
    const update = () => setStuck(window.scrollY > 28);
    update();
    window.addEventListener('scroll', update, { passive: true });
    return () => window.removeEventListener('scroll', update);
  }, []);
  return (
    <header
      className="public-header"
      data-stuck={stuck}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(e) => {
        if (open && e.key === 'Escape') {
          setOpen(false);
          menu.current?.focus();
        }
      }}
    >
      <Logo />
      <button
        ref={menu}
        className="icon-button mobile-menu"
        aria-label="Menu"
        aria-controls="site-nav"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? <X /> : <Menu />}
      </button>
      <nav id="site-nav" aria-label="Utama" data-open={open} onClick={() => setOpen(false)}>
        <Link href="/#demo">Demo</Link>
        <Link href="/#fitur">Untuk tim</Link>
        <Link href="/#paket">Paket</Link>
        <Link href="/#privasi">Privasi</Link>
        <Link href="/#faq">FAQ</Link>
        <Link className="mobile-start" href="/register">
          Mulai gratis
        </Link>
      </nav>
      <div className="public-actions">
        <ThemeToggle />
        <Link className="button primary" href="/register">
          Mulai gratis
        </Link>
        <Link href="/login" className="button secondary">
          Masuk <ArrowRight />
        </Link>
      </div>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="public-footer">
      <Logo />
      <InfoLinks />
    </footer>
  );
}

function InfoLinks() {
  return (
    <nav aria-label="Informasi">
      <Link href="/privacy">Privasi</Link>
      <Link href="/terms">Syarat layanan</Link>
      <Link href="/status">Status sistem</Link>
    </nav>
  );
}

export function Entry({
  children,
  pose = 'listen',
}: {
  children: React.ReactNode;
  pose?: EntryPose;
}) {
  return (
    <React.Suspense fallback={null}>
      <main className="entry">
        <header className="entry-header">
          <Link href="/" className="icon-button" aria-label="Kembali ke beranda">
            <ArrowLeft />
          </Link>
          <Logo />
          <ThemeToggle />
        </header>
        <div className="entry-stage">
          <EntryScene pose={pose} />
          <section className="entry-form" data-error={pose === 'error'}>
            {children}
          </section>
        </div>
        <InfoLinks />
      </main>
    </React.Suspense>
  );
}
