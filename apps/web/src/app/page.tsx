import Link from 'next/link';
import { PublicFooter, PublicHeader } from '@/components/chrome';
import { InstallPrompt } from '@/components/pwa';

const FEATURES = [
  {
    title: 'Transkrip Indonesia dan Inggris campur',
    body: 'Rapat yang bahasanya campur tetap ditranskrip per segmen dengan timestamp, jadi gampang dicari lagi dan dikoreksi.',
  },
  {
    title: 'Tanya saat rapat berjalan',
    body: '“Apa yang tadi diputuskan?” atau “Sebaiknya saya jawab apa?” Jawaban muncul dalam beberapa detik, lengkap dengan sitasi ke transkrip dan dokumenmu.',
  },
  {
    title: 'Pilih mode Cloud atau Privat',
    body: 'Cloud untuk hasil terbaik. Privat untuk data sensitif: audio dan transkrip tetap di perangkatmu, dengan kualitas yang lebih terbatas.',
  },
];

export default function LandingPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="flex-1">
        <section className="mx-auto w-full max-w-6xl px-4 pb-16 pt-14 sm:px-6 sm:pt-20">
          <div className="max-w-3xl">
            <h1 className="text-4xl font-bold leading-tight tracking-tight sm:text-5xl">
              Rapat selesai. Catatannya sudah ada.
            </h1>
            <p className="mt-5 text-lg text-zinc-600 dark:text-zinc-300">
              Rekam rapat, dapatkan transkrip dan ringkasan, lalu tanya apa saja.
              Jawabannya menyesuaikan konteksmu.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/register"
                className="inline-flex min-h-12 items-center rounded-lg bg-teal-700 px-6 py-3 font-medium text-white transition-colors hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600">
                Coba gratis
              </Link>
              <a href="#cara-kerja"
                className="inline-flex min-h-12 items-center rounded-lg border border-zinc-300 px-6 py-3 font-medium transition-colors hover:bg-zinc-50 focus-visible:outline-2 focus-visible:outline-teal-600 dark:border-zinc-600 dark:hover:bg-zinc-800">
                Lihat cara kerjanya
              </a>
            </div>
            <p className="mt-4 text-sm text-zinc-600 dark:text-zinc-400">
              Gratis 300 menit transkripsi per bulan. Tanpa kartu kredit.
            </p>
            <InstallPrompt variant="inline" />
          </div>

          <div aria-hidden className="mt-14 rounded-xl border border-zinc-200 p-5 dark:border-zinc-800 sm:p-8">
            <div className="grid gap-6 md:grid-cols-2">
              <div className="space-y-3 text-sm">
                <p className="flex items-center gap-2 font-medium">
                  <span className="rec-dot inline-block h-2.5 w-2.5 rounded-full bg-red-600" />
                  Merekam · 12:40
                </p>
                <p><span className="text-zinc-500">[12:40]</span> Klien bilang deadline-nya tanggal 5, budget disetujui 50 juta.</p>
                <p><span className="text-zinc-500">[13:02]</span> Oke, saya kirim revisi kontraknya besok pagi.</p>
              </div>
              <div className="border-t border-zinc-200 pt-5 text-sm dark:border-zinc-800 md:border-l md:border-t-0 md:pl-6 md:pt-0">
                <p className="font-medium">Kamu: Kapan deadline-nya?</p>
                <p className="mt-2 text-zinc-600 dark:text-zinc-300">
                  Deadline-nya tanggal 5 <span className="font-medium text-teal-800 dark:text-teal-200">[T2]</span>,
                  dan revisi kontrak dikirim besok pagi <span className="font-medium text-teal-800 dark:text-teal-200">[T3]</span>.
                </p>
                <p className="mt-3 text-xs text-zinc-500">
                  Jawaban AI bisa keliru. Periksa sitasi dan transkrip asli untuk hal penting.
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-6" aria-label="Fitur">
          <div className="grid gap-5 md:grid-cols-3">
            {FEATURES.map((f) => (
              <article key={f.title} className="border-t-2 border-teal-700 pt-5 dark:border-teal-500">
                <h2 className="text-lg font-semibold">{f.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-300">{f.body}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="cara-kerja" className="mx-auto w-full max-w-6xl scroll-mt-8 px-4 pb-16 sm:px-6">
          <h2 className="text-2xl font-semibold">Cara kerjanya</h2>
          <ol className="mt-6 grid gap-5 md:grid-cols-3">
            {[
              ['1. Rekam atau upload', 'Rekam tab rapat plus mikrofon, rekam tatap muka lewat mic, atau upload file audio/video yang sudah ada.'],
              ['2. Transkrip dan ringkasan', 'Recaps mentranskripsi per segmen dengan timestamp, lalu menyusun poin utama, keputusan, dan action items.'],
              ['3. Tanya apa saja', 'Bertanya saat rapat berjalan atau sesudahnya. Jawaban mengutip transkrip dan knowledge base pribadimu — dan bilang tidak ditemukan bila memang tidak ada.'],
            ].map(([title, body]) => (
              <li key={title} className="border-t border-zinc-200 pt-5 dark:border-zinc-800">
                <h3 className="font-semibold">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-300">{body}</p>
              </li>
            ))}
          </ol>
          <p className="mt-6 text-sm text-zinc-600 dark:text-zinc-300">
            Pastikan semua peserta tahu rapat ini direkam. Beberapa wilayah mewajibkan persetujuan.
            Recaps menampilkan banner persetujuan dan indikator rekaman yang jelas di setiap sesi —
            tidak ada perekaman diam-diam.
          </p>
        </section>

        <section className="mx-auto w-full max-w-6xl px-4 pb-20 sm:px-6">
          <div className="rounded-xl border border-teal-200 bg-teal-50 p-6 dark:border-teal-900 dark:bg-teal-950/40 sm:p-8">
            <h2 className="text-xl font-semibold">Jujur soal data</h2>
            <p className="mt-3 max-w-3xl leading-relaxed text-zinc-700 dark:text-zinc-200">
              Recaps adalah proyek yang masih dikembangkan. Kami terbuka soal bagaimana datamu diproses.{' '}
              <Link href="/privacy" className="font-medium text-teal-800 underline underline-offset-2 dark:text-teal-200">
                Baca Kebijakan Privasi
              </Link>.
            </p>
            <p className="mt-3 max-w-3xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-300">
              Mode Cloud tidak kami klaim “privacy-first”: audio diproses di server, dan potongan transkrip
              yang relevan dikirim ke penyedia AI untuk menghasilkan jawaban. Audio dihapus otomatis setelah
              transkrip jadi (bisa diubah), dan kamu bisa mengekspor atau menghapus semua datamu kapan saja.
              Untuk data sensitif, pakai mode Privat yang berjalan di perangkatmu.
            </p>
            <Link href="/register"
              className="mt-6 inline-flex min-h-12 items-center rounded-lg bg-teal-700 px-6 py-3 font-medium text-white transition-colors hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600">
              Coba gratis
            </Link>
          </div>
        </section>
      </main>
      <PublicFooter />
    </div>
  );
}
