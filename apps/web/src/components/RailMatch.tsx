'use client';

import { useEffect, useRef } from 'react';

// Each player has 144 poses at 60 Hz and 24 reactions looking up at the ball.
// The sheet has 12 columns. Positions are in CSS pixels, measured from the floor.
const HALF = 144;
const REACTIONS = 24;
const CELL = 96;
const FLOOR = 83;
const WIDTH = 208;

function smooth(value: number) {
  const t = Math.min(1, Math.max(0, value));
  return t * t * (3 - 2 * t);
}

function arc(value: number) {
  return value > 0 && value < 1 ? 4 * value * (1 - value) : 0;
}

function makeBall() {
  const ball = document.createElement('canvas');
  ball.width = ball.height = 48;
  const ctx = ball.getContext('2d')!;
  ctx.translate(24, 24);
  ctx.beginPath();
  ctx.arc(0, 0, 23, 0, Math.PI * 2);
  ctx.clip();
  ctx.fillStyle = '#ffe4a3';
  ctx.fillRect(-24, -24, 48, 48);
  ctx.fillStyle = '#9c5025';
  for (let i = 0; i < 6; i++) {
    ctx.beginPath();
    for (let j = 0; j < 5; j++) {
      const a = ((j + (i ? 0.5 : 0)) * 2 * Math.PI) / 5;
      ctx.lineTo((i ? 23 : 0) + 8 * Math.cos(a), 8 * Math.sin(a));
    }
    ctx.fill();
    ctx.rotate((2 * Math.PI) / 5);
  }
  const light = ctx.createRadialGradient(-10, -11, 1, 0, 0, 24);
  light.addColorStop(0, '#fff9');
  light.addColorStop(0.58, '#ffd48422');
  light.addColorStop(1, '#93390091');
  ctx.fillStyle = light;
  ctx.fillRect(-36, -36, 72, 72);
  return ball;
}

function paint(
  ctx: CanvasRenderingContext2D,
  poses: HTMLImageElement,
  ball: HTMLCanvasElement,
  frame: number,
) {
  const phase = frame % HALF;
  const t = phase / 60;
  const right = frame >= HALF;

  function shadow(x: number, width: number, opacity: number) {
    ctx.fillStyle = 'rgba(20, 13, 30, ' + opacity + ')';
    ctx.beginPath();
    ctx.ellipse(x, FLOOR, width, 2, 0, 0, 2 * Math.PI);
    ctx.fill();
  }

  function player(orange: boolean) {
    const active = right === orange;
    const gaze = Math.round(REACTIONS * Math.sqrt(h / 46));
    const pose = (orange ? HALF + REACTIONS : 0) + (active ? phase : gaze ? HALF + gaze - 1 : 0);
    const step = active ? smooth(t / 0.63) - smooth((t - 1.01) / 0.84) : 0;
    const leap = active ? arc((t - 1.01) / 0.84) : 0;
    const x = orange ? WIDTH - 27 - 16 * step : 27 + 16 * step;
    shadow(x, 20 - 5 * leap, 0.27 - 0.16 * leap);
    ctx.drawImage(
      poses,
      (pose % 12) * CELL,
      Math.floor(pose / 12) * CELL,
      CELL,
      CELL,
      x - 32,
      FLOOR - 60 - 17 * leap,
      64,
      64,
    );
  }

  ctx.clearRect(0, 0, WIDTH, 90);

  // Toe contact at pose 48. Each bounce keeps roughly half the previous
  // flight time, so its height drops quadratically under the same gravity.
  const flight = Math.max(0, t - 0.8);
  const h =
    46 * arc(flight / 0.74) + 11.5 * arc((flight - 0.74) / 0.37) + 2.875 * arc((flight - 1.11) / 0.185);
  const roll = Math.min(1, flight / 1.48);
  const travel = roll * (1.6 - 0.6 * roll);
  player(false);
  player(true);
  const x = 69 + 70 * (right ? 1 - travel : travel);
  shadow(x, 7 - h / 14, 0.27 - h / 225);
  ctx.save();
  ctx.translate(x, FLOOR - 7 - h);
  ctx.rotate((x - 69) / 7);
  ctx.drawImage(ball, -7.5, -7.5, 15, 15);
  ctx.restore();
}

export function RailMatch() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (!ref.current || !window.IntersectionObserver) return;
    const canvas = ref.current;
    const context = canvas.getContext('2d');
    if (!context) return;
    const ctx = context;
    const motion = matchMedia('(prefers-reduced-motion: no-preference)');
    const poses = new Image();
    poses.decoding = 'async';
    poses.fetchPriority = 'low';
    let visible = false;
    let raf = 0;
    let started = 0;
    let last = -1;
    let ball: HTMLCanvasElement | undefined;
    ctx.setTransform(2, 0, 0, 2, 0, 0);

    function stop() {
      cancelAnimationFrame(raf);
      raf = started = 0;
      last = -1;
      ctx.clearRect(0, 0, WIDTH, 90);
      canvas.classList.remove('playing');
    }
    function tick(now: number) {
      if (!started) started = now;
      const frame = Math.round(((now - started) * 60) / 1000);
      if (frame >= HALF * 2) return stop();
      if (frame !== last) {
        paint(ctx, poses, ball!, frame);
        if (last === -1) canvas.classList.add('playing');
        last = frame;
      }
      raf = requestAnimationFrame(tick);
    }
    function play() {
      // A motion preference change can arrive before the observer reports
      // that the sidebar was hidden by a viewport resize.
      if (!visible || document.hidden || !motion.matches || !canvas.getClientRects().length) return stop();
      if (raf) return;
      if (!poses.src) {
        poses.src = '/images/rail-match.webp';
      } else if (poses.complete && poses.naturalWidth) {
        ball ??= makeBall();
        raf = requestAnimationFrame(tick);
      }
    }
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      play();
    });
    poses.onload = play;
    observer.observe(canvas);
    document.addEventListener('visibilitychange', play);
    canvas.addEventListener('pointerenter', play);
    motion.addEventListener('change', play);
    return () => {
      poses.onload = null;
      observer.disconnect();
      document.removeEventListener('visibilitychange', play);
      canvas.removeEventListener('pointerenter', play);
      motion.removeEventListener('change', play);
      stop();
    };
  }, []);
  return <canvas ref={ref} className="rail-play" width="416" height="180" aria-hidden="true" />;
}
