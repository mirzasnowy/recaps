import type { Metadata } from 'next';
import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import { PublicHeader, PublicFooter } from '@/components/chrome';
import { PlanTickets } from '@/components/PlanTickets';

export const metadata: Metadata = {
  title: 'Paket dan harga',
  description: 'Bandingkan kuota transkripsi, pertanyaan AI, dan dokumen di Recaps Gratis dan Plus.',
};

export default function Pricing() {
  return (
    <div className="pricing">
      <PublicHeader />
      <main id="konten" tabIndex={-1}>
        <header>
          <h1>Paket dan harga</h1>
          <p>Transkrip langsung, tanya AI, dan ringkasan rapat tersedia di kedua paket.</p>
        </header>
        <PlanTickets
          freeAction={
            <Link className="button primary" href="/register">
              Mulai gratis <ArrowRight />
            </Link>
          }
          plusAction={
            <Link className="button secondary" href="/app/usage">
              Cek akses Plus <ArrowRight />
            </Link>
          }
        />
        <p className="pricing-note">
          Plus masih dalam tahap uji coba. Harga bisa berubah dan tidak ada tagihan nyata.
        </p>
      </main>
      <PublicFooter />
    </div>
  );
}
