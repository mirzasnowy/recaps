'use client';

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { LaserFlow, LASER_COLORS } from './LaserFlow';

function nextColor() {
  const key = 'recaps-hero-color';
  let previous: string | null = null;
  try {
    previous = sessionStorage.getItem(key);
  } catch {
    // Storage can be blocked in private browsing.
  }
  const palette = Object.values(LASER_COLORS).filter((color) => color !== previous);
  const color = palette[Math.floor(Math.random() * palette.length)];
  try {
    sessionStorage.setItem(key, color);
  } catch {
    // The current page still has its local color.
  }
  return color;
}

export function HeroLaser({ children, demo }: { children: ReactNode; demo: ReactNode }) {
  const stage = useRef<HTMLDivElement>(null);
  const surface = useRef<HTMLDivElement>(null);
  const chosen = useRef<string | null>(null);
  const [color, setColor] = useState('');
  const [axis, setAxis] = useState(0);
  const [resolution, setResolution] = useState(1);
  const [dark, setDark] = useState(true);
  const [reduce, setReduce] = useState(false);
  const [fallback, setFallback] = useState(false);
  const [contextVersion, setContextVersion] = useState(0);

  useEffect(() => {
    const hero = stage.current!;
    const frame = surface.current!;
    chosen.current ??= nextColor();
    setColor(chosen.current);
    // Keep CPU-rendered browsers responsive when a large canvas is visible.
    setResolution(navigator.hardwareConcurrency <= 4 ? 0.48 : 1);
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    const theme = () => setDark(document.documentElement.classList.contains('dark'));
    const preference = () => setReduce(motion.matches);
    const measure = () => {
      const box = hero.getBoundingClientRect();
      const rect = frame.getBoundingClientRect();
      if (!box.width) return;
      const x = rect.right - box.left - Math.min(150, rect.width * 0.13);
      hero.style.setProperty('--axis', x + 'px');
      hero.style.setProperty('--rim-y', rect.top - box.top + 'px');
      setAxis(x / box.width);
    };
    const size = new ResizeObserver(measure);
    size.observe(hero);
    size.observe(frame);
    const observer = new MutationObserver(theme);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    motion.addEventListener('change', preference);
    measure();
    theme();
    preference();
    return () => {
      size.disconnect();
      observer.disconnect();
      motion.removeEventListener('change', preference);
    };
  }, []);

  useEffect(() => {
    const canvas = stage.current?.querySelector('.hero-laser canvas');
    if (!(canvas instanceof HTMLCanvasElement)) return;
    setFallback(!canvas.getContext('webgl2'));
    const lost = (event: Event) => {
      event.preventDefault();
      setFallback(true);
    };
    // A restored context has lost all of its shader programs and buffers.
    const restored = () => setContextVersion((value) => value + 1);
    canvas.addEventListener('webglcontextlost', lost);
    canvas.addEventListener('webglcontextrestored', restored);
    return () => {
      canvas.removeEventListener('webglcontextlost', lost);
      canvas.removeEventListener('webglcontextrestored', restored);
    };
  }, [color, reduce, contextVersion]);

  return (
    <div className="hero-stage" ref={stage} data-fallback={fallback}>
      <div className="hero-laser" aria-hidden="true" data-color={color}>
        {color && (
          <LaserFlow
            key={String(reduce) + contextVersion}
            surfaceRef={surface}
            beamPosition={axis}
            color={color}
            theme={dark ? 'dark' : 'light'}
            intro
            fog={0.045}
            beamWidth={1.1}
            spread={1.5}
            spill={0.28}
            intensity={1.04}
            dust={0.82}
            pulse={0.94}
            speed={1.05}
            mouseInteraction={false}
            dpr={resolution}
          />
        )}
      </div>
      {children}
      <div className="preview-wrap" ref={surface} id="demo">
        {demo}
      </div>
    </div>
  );
}
