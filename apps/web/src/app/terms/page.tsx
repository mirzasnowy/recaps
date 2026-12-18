import type { Metadata } from 'next';
import Link from 'next/link';
import { PublicFooter, PublicHeader } from '@/components/chrome';

export const metadata: Metadata = { title: 'Syarat Layanan' };

const SECTIONS: [string, string[]][] = [
  ['Layanan', [
    'Recaps adalah asisten rapat: merekam (dengan persetujuan peserta), mentranskripsi, meringkas, dan menjawab pertanyaan berdasarkan transkrip rapat dan knowledge base pribadimu.',
    'Recaps adalah proyek yang masih dikembangkan dan disediakan apa adanya. Fitur, batas kuota, dan ketersediaan bisa berubah; perubahan penting akan diumumkan.',
  ]],
  ['Akun', [
    'Kamu bertanggung jawab atas keamanan akun dan kata sandimu, serta atas semua aktivitas di akunmu.',
    'Satu akun untuk satu orang. Token extension bersifat rahasia; cabut token yang bocor dari Pengaturan.',
  ]],
  ['Penggunaan yang dapat diterima', [
    'Dilarang merekam pihak lain tanpa hak atau persetujuan, memakai layanan untuk pengawasan, atau mengunggah konten ilegal.',
    'Kamu bertanggung jawab memberi tahu dan mendapat persetujuan peserta rapat. Beberapa wilayah mewajibkan persetujuan semua pihak.',
    'Akun yang melanggar dapat dibatasi atau ditutup.',
  ]],
  ['Batas penggunaan dan AI', [
    'Ada batas menit transkripsi, dokumen, dan pertanyaan AI per paket, serta rate limit per pengguna dan per IP. Kuota direset tanggal 1 (UTC).',
    'Jawaban AI bisa keliru. Periksa sitasi dan transkrip asli untuk hal penting. Jika jawaban tidak ada di konteks, sistem harus menyatakannya, bukan mengarang.',
    'Paket Plus saat ini berjalan dalam mode sandbox (latihan engineering) dan tidak menagih uang asli.',
  ]],
  ['Data dan privasi', [
    'Pemrosesan data diatur di Kebijakan Privasi. Kamu bisa mengekspor dan menghapus datamu kapan saja.',
    'Konten yang kamu upload tetap milikmu. Kamu memberi kami izin terbatas untuk memprosesnya hanya untuk menjalankan layanan untukmu.',
  ]],
  ['Penghentian layanan', [
    'Jika proyek dihentikan, kamu akan diberi pemberitahuan dan waktu untuk mengekspor data.',
    'Kamu bisa berhenti kapan saja dengan menghapus akunmu dari Pengaturan.',
  ]],
];

export default function TermsPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-12 sm:px-6">
        <h1 className="text-3xl font-bold">Syarat Layanan</h1>
        <p className="mt-3 text-zinc-600 dark:text-zinc-300">
          Dengan membuat akun, kamu setuju dengan syarat di bawah ini dan{' '}
          <Link href="/privacy" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Kebijakan Privasi</Link>.
        </p>
        {SECTIONS.map(([title, paras]) => (
          <section key={title} className="mt-8">
            <h2 className="text-xl font-semibold">{title}</h2>
            {paras.map((p) => (
              <p key={p.slice(0, 40)} className="mt-2 leading-relaxed text-zinc-700 dark:text-zinc-200">{p}</p>
            ))}
          </section>
        ))}
      </main>
      <PublicFooter />
    </div>
  );
}
