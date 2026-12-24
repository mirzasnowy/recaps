import {
  AudioLines,
  Building2,
  Clock3,
  FolderOpen,
  History,
  KeyRound,
  MessagesSquare,
  Radio,
  ScanEye,
  Users,
} from 'lucide-react';
import type { ReactNode } from 'react';
import { Friend } from './Cast';
import './plans.css';

// Keep these allowances aligned with apps/api/app/plans.py.
const benefits = [
  [AudioLines, '300 menit transkripsi per bulan', '1.500 menit transkripsi per bulan'],
  [Clock3, '90 menit per rapat', '3 jam per rapat'],
  [MessagesSquare, '50 pertanyaan AI per hari', '500 pertanyaan AI per hari'],
  [FolderOpen, '20 dokumen hingga 50 MB', '200 dokumen hingga 1 GB'],
  [Radio, '1 sesi langsung', '3 sesi langsung sekaligus'],
] as const;

// Roadmap only (ADR 008). This plan has no checkout or assigned quotas.
const planned = [
  [Building2, 'Pengelolaan organisasi'],
  [Users, 'Hak akses per peran'],
  [KeyRound, 'Masuk dengan SSO'],
  [ScanEye, 'Log audit aktivitas'],
  [History, 'Aturan retensi data'],
] as const;

type Plan = 'free' | 'plus' | 'enterprise';

function TicketArt({ plan }: { plan: Plan }) {
  return (
    <div className="ticket-art" aria-hidden="true">
      <svg
        className="ticket-trail"
        viewBox="0 0 42 38"
        preserveAspectRatio="none"
        shapeRendering="crispEdges"
      >
        <defs>
          <linearGradient id={'trail-' + plan} x2="1" y2="-.25">
            <stop stopColor="#678fff" />
            <stop offset=".48" stopColor="#b680f9" />
            <stop offset="1" stopColor={plan === 'enterprise' ? '#fa849e' : '#9587de'} />
          </linearGradient>
        </defs>
        <g fill={'url(#trail-' + plan + ')'}>
          <path
            opacity=".28"
            d="M0 37h5v-1h5v-2h4v-2h4v-3h3v-4h3v-4h3v-5h3v-5h3V7h3V4h3V2h3v7h-3v4h-3v4h-3v5h-3v4h-3v4h-3v3h-3v2h-5v2h-5v1H0z"
          />
          <path
            opacity=".54"
            d="M12 37h5v-1h5v-2h4v-3h3v-3h3v-3h3v-5h3v-4h2v-3h2v5h-2v4h-2v4h-3v3h-3v3h-3v2h-3v2h-4v1h-5v1h-5z"
          />
          <path d="M4 33h2v1H4zM10 31h2v1h-2zM15 27h1v1h-1zM24 15h1v1h-1zM30 9h1v1h-1zM36 3h1v1h-1zM38 28h1v1h-1zM32 34h2v1h-2z" />
        </g>
        <path
          className="pixel-glint"
          fill="#fff"
          d="M12 9h1v2h2v1h-2v2h-1v-2h-2v-1h2zM37 21h1v1h1v1h-1v1h-1v-1h-1v-1h1z"
        />
        {plan === 'enterprise' && (
          <path fill="#e79834" d="M34 5h1v2h2v1h-2v2h-1V8h-2V7h2zM10 21h1v1h1v1h-1v1h-1v-1H9v-1h1z" />
        )}
      </svg>
      {plan === 'plus' && <Friend index={2} size={65} />}
      <div className="ticket-mascot">
        <Friend index={plan === 'free' ? 1 : plan === 'plus' ? 0 : 3} size={108} />
        {plan === 'enterprise' && (
          <svg className="ticket-crown" viewBox="0 0 17 12" fill="none">
            <path fill="#be6639" d="M0 2h3v2h2v2h1V3h1V1h3v2h1v3h1V4h2V2h3v4h-1v3h-1v3H2V9H1V6H0Z" />
            <path fill="#ffb542" d="M1 3h1v2h2v2h3V4h1V2h1v2h1v3h3V5h2V3h1v3h-1v3h-1v2H3V9H2V6H1Z" />
            <path fill="#ffe681" d="M2 6h1v1h4V5h1V3h1v2h1v2h4v1H3V7H2ZM3 10h11v1H3Z" />
            <path fill="#fff6ce" d="M3 8h2v1H3zM8 5h1v2H8z" />
            <path fill="#dc5c78" d="M8 8h1v2H8z" />
          </svg>
        )}
      </div>
    </div>
  );
}

export function PlanTickets({ freeAction, plusAction }: { freeAction: ReactNode; plusAction: ReactNode }) {
  return (
    <div className="plan-comparison">
      <div className="plan-grid">
        {(['free', 'plus'] as const).map((plan) => {
          const plus = plan === 'plus';
          return (
            <article className="plan-pass" key={plan} data-plan={plan} aria-labelledby={'plan-' + plan}>
              <header>
                <TicketArt plan={plan} />
                <h2 id={'plan-' + plan}>{plus ? 'Plus' : 'Gratis'}</h2>
                <p>
                  <strong>{plus ? 'Rp99.000' : 'Rp0'}</strong> / bulan
                </p>
                <span>{plus ? 'Harga simulasi' : 'Tanpa kartu kredit'}</span>
              </header>
              <ul>
                {benefits.map(([Icon, freeText, plusText]) => (
                  <li key={freeText}>
                    <Icon aria-hidden="true" />
                    {plus ? plusText : freeText}
                  </li>
                ))}
              </ul>
              <footer>{plus ? plusAction : freeAction}</footer>
            </article>
          );
        })}
        <article className="plan-pass" data-plan="enterprise" aria-labelledby="plan-enterprise">
          <header>
            <TicketArt plan="enterprise" />
            <h2 id="plan-enterprise">Enterprise</h2>
            <p>
              <strong>Untuk tim</strong>
            </p>
            <span>Dalam rencana</span>
          </header>
          <ul aria-label="Rencana fitur Enterprise">
            {planned.map(([Icon, label]) => (
              <li key={label}>
                <Icon aria-hidden="true" />
                {label}
              </li>
            ))}
          </ul>
          <footer>
            <span>Harga belum ditetapkan</span>
          </footer>
        </article>
      </div>
    </div>
  );
}
