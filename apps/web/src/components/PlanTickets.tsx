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
      <svg viewBox="0 0 200 150" preserveAspectRatio="none" fill="none" stroke="currentColor">
        {Array.from({ length: 18 }, (_, i) => (
          <path
            key={i}
            d={
              plan === 'enterprise'
                ? `M-8 ${70 + i * 6} C${84 + i * 4} ${180 - i * 2} ${80 - i * 3} ${38 - i * 7} 215 ${15 + i * 4}`
                : plan === 'plus'
                  ? `M-40 ${145 + i * 4} Q${138 - i * 6} ${159 - i * 3} ${170 + i * 4} -20`
                  : `M-30 ${110 + i * 4} Q${50 + i * 5} ${182 - i * 3} 210 ${55 - i * 5}`
            }
          />
        ))}
      </svg>
      {plan === 'plus' && <Friend index={2} size={65} />}
      <Friend index={plan === 'free' ? 1 : plan === 'plus' ? 0 : 3} size={108} />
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
