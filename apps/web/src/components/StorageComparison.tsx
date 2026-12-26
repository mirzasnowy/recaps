'use client';

import { ArrowUpRight } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useRef } from 'react';

type Cell = { x: number; y: number };

function pixels(inShape: (x: number, y: number) => boolean) {
  const cells: Cell[] = [];
  for (let y = -11; y <= 11; y++) {
    for (let x = -17; x <= 17; x++) if (inShape(x, y)) cells.push({ x, y });
  }
  return cells;
}

const cloud = pixels((x, y) => {
  const left = Math.hypot(x + 9, y - 2) < 6.2;
  const right = Math.hypot(x - 9, y - 1) < 7.2;
  const middle = Math.hypot(x + 1, y + 2) < 8.4 || (Math.abs(x) < 10 && y >= 1 && y <= 8);
  const arrow =
    (Math.abs(x) <= 1 && y >= -2 && y <= 5) || (y >= -4 && y <= 0 && Math.abs(x) <= y + 4);
  return (left || right || middle) && !arrow;
});
const lock = pixels((x, y) => {
  const radius = Math.hypot(x, Math.min(y + 4, 0));
  const shackle = radius <= 7.3 && radius >= 4 && y <= -1;
  const body = Math.abs(x) <= 10 && y >= -2 && y <= 10 && Math.abs(x) + Math.abs(y - 4) <= 14;
  const key = Math.hypot(x, y - 3) < 2.4 || (Math.abs(x) <= 1 && y >= 4 && y <= 7);
  return (shackle || body) && !key;
});
const count = Math.max(cloud.length, lock.length);
const clamp = (n: number) => Math.min(1, Math.max(0, n));
const smooth = (t: number) => t * t * (3 - 2 * t);

// Match pixels by row, then fan them apart and reassemble them in the other silhouette.
function draw(ctx: CanvasRenderingContext2D, position: number) {
  ctx.clearRect(0, 0, 720, 480);
  const gradient = ctx.createLinearGradient(85, 390, 630, 60);
  gradient.addColorStop(0, '#7cc9ed');
  gradient.addColorStop(0.35, '#9699fc');
  gradient.addColorStop(0.57, '#d9a7ff');
  gradient.addColorStop(0.8, '#fe9eac');
  gradient.addColorStop(1, '#ffce87');
  const spread = Math.sin(position * Math.PI);
  for (let i = 0; i < count; i++) {
    const a = cloud[Math.floor((i * cloud.length) / count)];
    const b = lock[Math.floor((i * lock.length) / count)];
    const t = smooth(clamp(position * 1.6 - (0.6 * i) / count));
    const x = 351 + (a.x + (b.x - a.x) * t) * 20 + Math.sin(i * 12.3) * spread * 45;
    const y = 231 + (a.y + (b.y - a.y) * t) * 20 + Math.cos(i * 7.5) * spread * 47;
    const size = 17.8 - spread * (4 + 3 * Math.sin(i));
    ctx.fillStyle = gradient;
    ctx.fillRect(x, y, size, size);
    ctx.fillStyle = 'rgba(255,255,255,.32)';
    ctx.fillRect(x, y, size, 2);
    ctx.fillStyle = 'rgba(32,18,69,.14)';
    ctx.fillRect(x, y + size - 3, size, 3);
  }
}

export function StorageComparison() {
  const container = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = container.current!;
    const context = canvas.current!.getContext('2d');
    if (!context) return;
    const ctx = context;
    const [remote, local] = el.querySelectorAll('article');
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    let frame = 0;
    let last = 0;
    let position = 0;
    let goal = 0;
    function advance(time: number) {
      const step = Math.max(0, Math.min(time - last, 40)) / 720;
      last = time;
      position =
        goal > position ? Math.min(goal, position + step) : Math.max(goal, position - step);
      if (reduced.matches) position = goal;
      draw(ctx, position);
      frame = position === goal ? 0 : requestAnimationFrame(advance);
    }
    function show(mode: number) {
      if (goal === mode) return;
      goal = mode;
      el.dataset.active = mode ? 'local' : 'cloud';
      if (!frame) {
        last = performance.now();
        frame = requestAnimationFrame(advance);
      }
    }
    function sync() {
      const midpoint = local.getBoundingClientRect().top;
      const threshold =
        window.innerWidth <= 760 ? window.innerHeight * 0.64 : window.innerHeight * 0.5;
      show(midpoint < threshold ? 1 : 0);
    }
    const fromTarget = (event: Event) => show(local.contains(event.target as Node) ? 1 : 0);
    for (const article of [remote, local]) {
      article.addEventListener('mouseenter', fromTarget);
      article.addEventListener('focusin', fromTarget);
    }
    el.addEventListener('mouseleave', sync);
    window.addEventListener('scroll', sync, { passive: true });
    window.addEventListener('resize', sync);
    draw(ctx, 0);
    sync();
    return () => {
      cancelAnimationFrame(frame);
      for (const article of [remote, local]) {
        article.removeEventListener('mouseenter', fromTarget);
        article.removeEventListener('focusin', fromTarget);
      }
      el.removeEventListener('mouseleave', sync);
      window.removeEventListener('scroll', sync);
      window.removeEventListener('resize', sync);
    };
  }, []);

  return (
    <div className="modes" ref={container} data-active="cloud">
      <div className="mode-art" aria-hidden="true">
        <canvas ref={canvas} width="720" height="480" />
      </div>
      <div className="mode-copy">
        <article>
          <h3>Cloud</h3>
          <p>
            Server Recaps memproses rekaman. Tanya AI tentang isi rapat, lalu cek kutipannya di
            transkrip atau dokumen tim.
          </p>
          <Link href="/privacy">
            Cara Recaps mengelola data <ArrowUpRight />
          </Link>
        </article>
        <article>
          <h3>Privat</h3>
          <p>
            Audio dan catatan tersimpan di browser ini. Ketik sendiri atau gunakan pengenalan suara
            browser yang bisa melibatkan layanan eksternal.
          </p>
          <Link href="/app/private">
            Buka ruang privat <ArrowUpRight />
          </Link>
        </article>
      </div>
    </div>
  );
}
