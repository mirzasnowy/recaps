import Link from 'next/link';
import { PublicFooter, PublicHeader } from '@/components/chrome';

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center justify-center px-4 py-20 text-center">
        <p className="text-sm font-medium text-teal-700 dark:text-teal-300">404</p>
        <h1 className="mt-2 text-3xl font-semibold">Halaman tidak ditemukan</h1>
        <p className="mt-3 text-zinc-600 dark:text-zinc-300">
          Ada yang salah di sisi kami. Sudah tercatat. Coba lagi sebentar lagi.
        </p>
        <Link href="/"
          className="mt-8 rounded-lg bg-teal-700 px-5 py-2.5 font-medium text-white hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600">
          Kembali ke beranda
        </Link>
      </main>
      <PublicFooter />
    </div>
  );
}
