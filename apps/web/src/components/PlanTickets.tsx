'use client';

import { useQuery } from '@tanstack/react-query';
import { AudioLines, Clock3, FolderOpen, MessagesSquare, Radio } from 'lucide-react';
import type { ReactNode } from 'react';
import { useOptions } from './Access';
import { currentUser } from '@/lib/api';
import { isUnauthorized } from '@/lib/errors';
import { Friend } from './Cast';
import './plans.css';

const format = new Intl.NumberFormat('id-ID');

// Roadmap only (ADR 008). This plan has no checkout or assigned quotas.
const planned = [
  ['Pengelolaan organisasi', 'M3 21h18M5 21V4h8v17m0-11h7v11M8.5 8h1m-1 4h1m-1 4h1m7-2h.5m-.5 3h.5'],
  [
    'Hak akses per peran',
    'M2 21a7 7 0 0 1 14 0M9 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8M16 4a4 4 0 0 1 0 8m2 2q4 1 4 7',
  ],
  ['Masuk dengan SSO', 'M16 3a5 5 0 1 0 0 10 5 5 0 0 0 0-10m-4 9-9 9m2-2 2 2m1-5 2 2'],
  [
    'Log audit aktivitas',
    'M3 7V4h4m10 0h4v3m0 10v3h-4M7 20H3v-3m0-5q9-12 18 0-9 12-18 0ZM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',
  ],
  ['Aturan retensi data', 'M3 5v5h5m-5 0a9 9 0 1 1 .5 6M12 7v6l4 2'],
] as const;

const planOrder = ['free', 'plus', 'enterprise'] as const;
type Plan = (typeof planOrder)[number];

function PlanCard({
  plan,
  activePlan,
  children,
}: {
  plan: Plan;
  activePlan: string | null;
  children: ReactNode;
}) {
  const activeIndex = planOrder.findIndex((tier) => tier === activePlan);
  const higher = activeIndex >= 0 && planOrder.indexOf(plan) > activeIndex;
  return (
    <div className="plan-slot" data-higher={higher}>
      <article className="plan-pass" data-plan={plan} aria-labelledby={'plan-' + plan}>
        {children}
      </article>
    </div>
  );
}

function TicketArt({ plan }: { plan: Plan }) {
  return (
    <div className="ticket-art" aria-hidden="true">
      {plan === 'plus' && <Friend index={2} size={65} />}
      <div className="ticket-mascot">
        <Friend index={plan === 'free' ? 1 : plan === 'plus' ? 0 : 3} size={108} />
        {plan === 'enterprise' && (
          <svg className="ticket-crown" viewBox="0 0 260 260" fill="#ffe7ab">
            <defs>
              <linearGradient id="crown-gold" x2="0" y2="1">
                <stop stopColor="#ffe6a0" />
                <stop offset=".52" stopColor="#edbd5b" />
                <stop offset="1" stopColor="#b57b2c" />
              </linearGradient>
            </defs>
            <path d="M-16-7Q-12 9 2 13Q-12 17-16 33Q-20 17-34 13Q-20 9-16-7Z" />
            <path d="M260 89Q263 100 274 104Q263 108 260 119Q257 108 246 104Q257 100 260 89Z" />
            <path opacity=".7" d="M-50 169Q-48 177-40 179Q-48 181-50 189Q-52 181-60 179Q-52 177-50 169Z" />
            <g transform="translate(138 30) rotate(7)">
              <g className="crown-jewel">
                <path
                  fill="url(#crown-gold)"
                  d="M-50-25L-25-10L0-39L25-10L50-25L48 20Q48 29 40 29H-40Q-48 29-48 20Z"
                />
                <circle cx="-50" cy="-25" r="9" />
                <circle cy="-39" r="9" />
                <circle cx="50" cy="-25" r="9" />
                <rect x="-44" y="23" width="88" height="16" rx="8" fill="#c9933e" />
                <circle cy="11" r="7" fill="#f27f92" />
              </g>
            </g>
          </svg>
        )}
      </div>
    </div>
  );
}

type PlanActions = { freeAction: ReactNode; plusAction: ReactNode };

export function PublicPlanTickets(actions: PlanActions) {
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser, retry: false });
  const activePlan = isUnauthorized(me.error) ? 'free' : (me.data?.plan ?? null);
  return <PlanTickets {...actions} activePlan={activePlan} />;
}

export function PlanTickets({
  freeAction,
  plusAction,
  activePlan,
}: PlanActions & { activePlan: string | null }) {
  const options = useOptions();
  return (
    <div className="plan-comparison">
      <p className="hint">Kedua paket mendukung kunci sendiri (BYOK) dengan batas laju.
        Jatah AI Recaps berlaku untuk pemakaian yang dibiayai Recaps.</p>
      <div className="plan-grid">
        {(['free', 'plus'] as const).map((plan) => {
          const plus = plan === 'plus';
          const limits = options.data?.plans?.[plan];
          const benefits = limits ? [
            [AudioLines, format.format(limits.minutes_per_month) +
              (plus ? ' menit transkripsi per bulan' : ' menit sekali setelah verifikasi')],
            [Clock3, format.format(limits.max_meeting_minutes) + ' menit per rapat'],
            [MessagesSquare, format.format(limits.asks_per_day) +
              (plus ? ' permintaan AI Recaps per hari' : ' permintaan AI Recaps sekali')],
            [FolderOpen, format.format(limits.max_docs) +
              ' dokumen hingga ' + format.format(limits.max_kb_bytes / 1_000_000) + ' MB'],
            ...(limits.live_sessions ?
              [[Radio, format.format(limits.live_sessions) + ' sesi live bersamaan']] as const : []),
            [Radio, plus ? '200 salinan · teks 100 MB, audio 1 GB' : '20 salinan teks · 10 MB'],
          ] as const : [];
          return (
            <PlanCard key={plan} plan={plan} activePlan={activePlan}>
              <header>
                <TicketArt plan={plan} />
                <h2 id={'plan-' + plan}>{plus ? 'Plus' : 'Gratis'}</h2>
                <p>
                  <strong>{plus ? 'Rp99.000' : 'Rp0'}</strong> / bulan
                </p>
                <span>{plus ? options.data?.billing_live
                  ? 'Berlangganan bulanan' : 'Harga rencana · pembayaran belum dibuka'
                  : 'Tanpa kartu kredit'}</span>
              </header>
              <ul>
                {benefits.map(([Icon, text]) => (
                  <li key={text}>
                    <Icon aria-hidden="true" />
                    {text}
                  </li>
                ))}
              </ul>
              <footer>{plus ? plusAction : freeAction}</footer>
            </PlanCard>
          );
        })}
        <PlanCard plan="enterprise" activePlan={activePlan}>
          <header>
            <TicketArt plan="enterprise" />
            <h2 id="plan-enterprise">Enterprise</h2>
            <p>
              <strong>Untuk tim</strong>
            </p>
            <span>Dalam rencana</span>
          </header>
          <ul aria-label="Rencana fitur Enterprise">
            {planned.map(([label, path]) => (
              <li key={label}>
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  aria-hidden="true"
                >
                  <path d={path} />
                </svg>
                {label}
              </li>
            ))}
          </ul>
          <footer>
            <span>Harga belum ditetapkan</span>
          </footer>
        </PlanCard>
      </div>
    </div>
  );
}
