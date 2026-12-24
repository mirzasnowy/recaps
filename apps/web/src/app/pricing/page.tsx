import type { Metadata } from 'next';
import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import { PublicHeader, PublicFooter } from '@/components/chrome';
import { PublicPlanTickets } from '@/components/PlanTickets';

export const metadata: Metadata = {
  title: 'Paket dan harga',
  description: 'Bandingkan Recaps Gratis, Plus, dan rencana fitur Enterprise.',
};

export default function Pricing() {
  return (
    <div className="pricing">
      <PublicHeader />
      <main id="konten" tabIndex={-1}>
        <header>
          <h1>Paket dan harga</h1>
          <p>Mulai tanpa akun di perangkat ini. Pakai kunci AI sendiri di semua paket atau pilih AI Recaps dengan akun.</p>
        </header>
        <PublicPlanTickets
          freeAction={
            <Link className="button primary" href="/register">
              Buat akun gratis <ArrowRight />
            </Link>
          }
          plusAction={
            <Link className="button secondary" href="/app/usage">
              Cek akses Plus <ArrowRight />
            </Link>
          }
        />
        <p className="pricing-note">
          Kredit Gratis diberikan satu kali. Plus diperbarui tiap bulan. Pemakaian kunci sendiri ditagih oleh penyedia. <Link href="/app">Mulai tanpa akun</Link>
        </p>
      </main>
      <PublicFooter />
    </div>
  );
}
