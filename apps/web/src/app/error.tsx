'use client';

import Link from 'next/link';

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-2xl flex-col items-center justify-center px-4 py-20 text-center">
      <p className="text-sm font-medium text-teal-700 dark:text-teal-300">500</p>
      <h1 className="mt-2 text-3xl font-semibold">Ada yang salah di sisi kami</h1>
      <p className="mt-3 text-zinc-600 dark:text-zinc-300">
        Ada yang salah di sisi kami. Sudah tercatat. Coba lagi sebentar lagi.
      </p>
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <button type="button" onClick={reset}
          className="rounded-lg bg-teal-700 px-5 py-2.5 font-medium text-white hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600">
          Coba lagi
        </button>
        <Link href="/"
          className="rounded-lg border border-zinc-300 px-5 py-2.5 font-medium hover:bg-zinc-50 focus-visible:outline-2 focus-visible:outline-teal-600 dark:border-zinc-600 dark:hover:bg-zinc-800">
          Kembali ke beranda
        </Link>
      </div>
    </main>
  );
}
