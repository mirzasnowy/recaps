'use client';

import { useEffect, useRef, type ReactNode } from 'react';
import { Friend } from './Cast';

const voices = { listen: 0, think: 1, write: 2, lock: 3, error: 3 };
export type EntryPose = keyof typeof voices;
const levels = [
  [1, 1, 2, 1, 3, 4, 2, 1, 3, 6, 9, 5, 3, 7, 4, 2, 1],
  [2, 4, 7, 4, 10, 8, 4, 2, 1, 2, 4, 6, 3, 1, 2, 1, 1],
];

function Meter({ side }: { side: number }) {
  return (
    <svg viewBox="0 0 119 72" fill="currentColor">
      {levels[side].map((height, i) => (
        <rect
          key={i}
          x={i * 7}
          y={36 - height * 3}
          rx="2"
          width="4"
          height={height * 6}
          style={{ animationDelay: `-${(i % 7) * 0.09}s` }}
        />
      ))}
    </svg>
  );
}

export function EntryScene({ pose, children }: { pose: EntryPose; children: ReactNode }) {
  const scene = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  // A short response to input events. No microphone access or field values.
  function pulse() {
    scene.current?.setAttribute('data-active', '');
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => scene.current?.removeAttribute('data-active'), 520);
  }

  return (
    <div className="entry-stage" onInput={pulse}>
      <div ref={scene} className="entry-scene" aria-hidden="true">
        <Meter side={0} />
        <Friend key={pose} index={voices[pose]} size={112} priority />
        <Meter side={1} />
      </div>
      <section className="entry-form" data-error={pose === 'error'}>
        {children}
      </section>
    </div>
  );
}
