import Link from 'next/link';
import { Entry } from '@/components/chrome';
export default function NotFound() {
  return (
    <Entry pose="error">
      <h1>Halaman tidak ditemukan</h1>
      <p className="muted mb-6">Tautannya mungkin berubah. Kamu bisa membuka daftar rapat atau kembali ke beranda.</p>
      <Link href="/app" className="button primary">Buka rapat saya</Link>
      <Link href="/" className="text-action">
        Ke beranda
      </Link>
    </Entry>
  );
}
