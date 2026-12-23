import Link from 'next/link';
import { Entry } from '@/components/chrome';
export default function NotFound() {
  return (
    <Entry pose="error">
      <h1>Halaman tidak ditemukan</h1>
      <p className="muted mb-6">Periksa kembali tautanmu atau kembali ke beranda.</p>
      <Link href="/" className="button primary">
        Ke beranda
      </Link>
    </Entry>
  );
}
