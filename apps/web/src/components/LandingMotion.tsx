'use client';

import { useEffect, useRef, type ReactNode } from 'react';

const clamp = (value: number) => Math.max(0, Math.min(1, value));
const smooth = (value: number) => value * value * (3 - 2 * value);

export function LandingMotion({ children }: { children: ReactNode }) {
  const main = useRef<HTMLElement>(null);

  useEffect(() => {
    const root = main.current!;
    const hero = root.querySelector<HTMLElement>('.intro')!;
    const preview = root.querySelector<HTMLElement>('.preview-wrap')!;
    const cards = Array.from(root.querySelectorAll<HTMLElement>('.crew article'));
    const plan = root.querySelector<HTMLElement>('.plan')!;
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    let frame = 0;

    function set(el: HTMLElement, property: string, amount: number) {
      const value = amount.toFixed(4);
      if (el.style.getPropertyValue(property) !== value) el.style.setProperty(property, value);
    }

    function draw() {
      frame = 0;
      const h = window.innerHeight;
      const room = preview.getBoundingClientRect();
      const boxes = cards.map((card) => card.getBoundingClientRect());
      const ticket = plan.getBoundingClientRect();
      const distance = room.top + window.scrollY;
      const travel = clamp(window.scrollY / Math.max(1, distance - Math.min(h * 0.18, 150)));

      set(hero, '--travel', travel);
      set(preview, '--fold', 1 - travel);
      set(preview, '--leave', clamp((h * 0.57 - room.bottom) / (h * 0.64)));

      boxes.forEach((box, i) => {
        const offset = window.innerWidth > 760 && i % 2 === 1 ? 0.06 : 0;
        const progress = clamp((0.99 - offset - box.top / h) / 0.42);
        const drift = clamp((0.64 - box.top / h) / 0.7);
        set(cards[i], '--reveal', smooth(clamp(progress / 0.81)));
        set(cards[i], '--figure', smooth(clamp((progress - 0.15) / 0.85)));
        set(cards[i], '--drift', smooth(drift));
      });
      // The stationary section keeps the hinge stable in both scroll directions.
      const unfold = smooth(clamp((0.76 - ticket.top / h) / 0.47));
      set(plan, '--unfold', unfold);
    }

    function schedule() {
      if (!frame && !reduced.matches) frame = requestAnimationFrame(draw);
    }
    function resetMotion() {
      cancelAnimationFrame(frame);
      frame = 0;
      if (!reduced.matches) return draw();
      for (const el of [hero, preview, ...cards, plan]) {
        for (const key of [
          '--travel',
          '--fold',
          '--leave',
          '--reveal',
          '--figure',
          '--drift',
          '--unfold',
        ]) {
          el.style.removeProperty(key);
        }
      }
    }
    const resize = new ResizeObserver(schedule);
    [hero, preview, ...cards, plan].forEach((el) => resize.observe(el));
    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule);
    reduced.addEventListener('change', resetMotion);
    resetMotion();
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      reduced.removeEventListener('change', resetMotion);
      window.removeEventListener('scroll', schedule);
      window.removeEventListener('resize', schedule);
    };
  }, []);

  return (
    <main id="konten" tabIndex={-1} ref={main}>
      {children}
    </main>
  );
}
