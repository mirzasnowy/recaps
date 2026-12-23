'use client';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { usePathname } from 'next/navigation';
import {
  ArrowUpRight,
  AudioLines,
  Search,
  PanelLeftClose,
  PanelLeftOpen,
  X,
  type LucideIcon,
} from 'lucide-react';
import type { Meeting } from '@/lib/types';
import { apiFetch } from '@/lib/api';
import { Friend } from './Cast';

type Item = { href: string; name: string; icon: LucideIcon };
export function WorkspaceControls({
  items,
  focus,
  toggle,
  local,
}: {
  items: Item[];
  focus: boolean;
  toggle: () => void;
  local: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [raw, setRaw] = useState('');
  const [query, setQuery] = useState('');
  const path = usePathname();
  const close = () => {
    dialog.current?.close();
    setRaw('');
    setQuery('');
  };
  function open() {
    if (document.querySelector('dialog[open]')) return;
    dialog.current?.showModal();
    input.current?.focus();
  }
  useEffect(() => {
    const listen = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== 'k' || !(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      if (dialog.current?.open) close();
      else open();
    };
    window.addEventListener('keydown', listen);
    return () => window.removeEventListener('keydown', listen);
  }, []);
  useEffect(close, [path]);
  useEffect(() => {
    const timer = setTimeout(() => setQuery(raw.trim()), 220);
    return () => clearTimeout(timer);
  }, [raw]);
  const found = useQuery({
    queryKey: ['quick-find', query],
    enabled: !!query && !local,
    queryFn: ({ signal }) =>
      apiFetch<{ items: Meeting[] }>(`/meetings?limit=6&q=${encodeURIComponent(query)}`, { signal }),
    gcTime: 0,
    retry: false,
  });
  const matching = items.filter((i) => i.name.toLowerCase().includes(raw.toLowerCase().trim()));
  const results =
    raw.trim() && query === raw.trim() && !local
      ? (found.data?.items ?? []).map((m) => ({ name: m.title, href: '/app/m/' + m.id, icon: AudioLines }))
      : [];
  const label = focus ? 'Tampilkan bilah samping' : 'Sembunyikan bilah samping';
  return (
    <>
      <button
        className="quick-trigger"
        onClick={open}
        type="button"
        aria-keyshortcuts="Control+k Meta+k"
        aria-label="Cari halaman atau rapat"
      >
        <Search size={16} />
        <span>Cari</span>
        <kbd>Ctrl K</kbd>
      </button>
      <button className="icon-button focus-toggle" onClick={toggle} aria-label={label} title={label}>
        {focus ? <PanelLeftOpen /> : <PanelLeftClose />}
      </button>
      <dialog
        ref={dialog}
        className="quick-panel"
        aria-label="Pencarian cepat"
        onClose={close}
        onClick={(e) => {
          if (e.target === e.currentTarget) close();
        }}
        onKeyDown={(e) => {
          const links = Array.from(dialog.current?.querySelectorAll('a') ?? []);
          const current = links.findIndex((l) => l === document.activeElement);
          if (e.key === 'Enter' && e.target === input.current) {
            e.preventDefault();
            links[0]?.click();
          }
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            const next = current + (e.key === 'ArrowDown' ? 1 : -1);
            if (next === -1) input.current?.focus();
            else links[(next + links.length) % links.length]?.focus();
          }
        }}
      >
        <div>
          <div className="quick-input">
            <Search size={20} />
            <input
              type="search"
              ref={input}
              aria-label="Kata pencarian"
              maxLength={300}
              placeholder={local ? 'Cari halaman' : 'Cari judul rapat atau halaman'}
              value={raw}
              onChange={(e) => setRaw(e.target.value)}
            />
            <button type="button" className="icon-button" onClick={close} aria-label="Tutup pencarian">
              <X />
            </button>
          </div>
          <div className="quick-list">
            <p className="hint" aria-live="polite">
              {local
                ? 'Hanya halaman. Catatan privat tetap di perangkat.'
                : found.isFetching
                  ? 'Mencari…'
                  : found.isError
                    ? 'Gagal memuat rapat. Coba lagi.'
                    : !matching.length && !results.length
                      ? 'Tidak ada hasil.'
                      : results.length
                        ? 'Hasil pencarian'
                        : 'Buka halaman'}
            </p>
            {[...results, ...matching].map(({ name, href, icon: Icon }) => (
              <Link key={href} href={href} onClick={close}>
                <Icon size={18} />
                <span>{name}</span>
                <ArrowUpRight size={16} />
              </Link>
            ))}
          </div>
        </div>
      </dialog>
    </>
  );
}

const cast: Record<string, number> = {
  '/app/live': 0,
  '/app/new': 1,
  '/app/private': 3,
  '/app/kb': 2,
  '/app/settings': 0,
  '/app/usage': 1,
};
export function SectionArt({ path }: { path: string }) {
  const index = cast[path];
  if (index === undefined) return null;
  return (
    <div className="section-art" aria-hidden="true">
      <svg viewBox="0 0 196 46" fill="none">
        {Array.from({ length: 37 }, (_, i) => {
          const height =
            4 + Math.round(38 * Math.abs(Math.sin((i + index) * 0.47)) * Math.sin((i / 37) * Math.PI) ** 2);
          return (
            <rect
              x={i * 5.3}
              y={23 - height / 2}
              width={3}
              height={height}
              rx={1.5}
              fill="currentColor"
              key={i}
              style={{ animationDelay: i * 22 + 'ms' }}
            />
          );
        })}
      </svg>
      <Friend index={index} size={74} />
    </div>
  );
}
