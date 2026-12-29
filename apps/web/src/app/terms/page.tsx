import type { Metadata } from 'next';
import Link from 'next/link';
import { PublicFooter, PublicHeader } from '@/components/chrome';

export const metadata: Metadata = { title: 'Syarat Layanan' };

const SECTIONS: [string, string[]][] = [
  [
    'Layanan',
    [
      'Recaps adalah asisten rapat: merekam (dengan persetujuan peserta), mentranskripsi, meringkas, dan menjawab pertanyaan berdasarkan transkrip rapat dan knowledge base pribadimu.',
      'Recaps adalah proyek yang masih dikembangkan dan disediakan apa adanya. Fitur, batas kuota, dan ketersediaan bisa berubah; perubahan penting akan diumumkan.',
    ],
  ],
  [
    'Akun',
    [
      'Kamu bertanggung jawab atas keamanan akun dan kata sandimu, serta atas semua aktivitas di akunmu.',
      'Satu akun untuk satu orang. Token extension bersifat rahasia; cabut token yang bocor dari Pengaturan.',
    ],
  ],
  [
    'Penggunaan yang dapat diterima',
    [
      'Dilarang merekam pihak lain tanpa hak atau persetujuan, memakai layanan untuk pengawasan, atau mengunggah konten ilegal.',
      'Sebelum merekam atau mengunggah rekaman, beri tahu semua peserta tentang tujuan, penyimpanan, dan layanan AI yang akan digunakan. Pastikan semua peserta setuju. Jika ada yang menolak, jangan mulai atau lanjutkan rekaman.',
      'Akun yang melanggar dapat dibatasi atau ditutup.',
    ],
  ],
  [
    'Batas penggunaan dan AI',
    [
      'Ada batas menit transkripsi, dokumen, dan pertanyaan AI per paket, serta rate limit per pengguna dan per IP. Akun Gratis baru mendapat kredit sekali setelah verifikasi. Menit Plus diperbarui tanggal 1 dan batas permintaan AI Plus setiap hari (UTC).',
      'Jawaban AI bisa keliru. Periksa sitasi dan transkrip asli untuk hal penting. Jika jawaban tidak ada di konteks, sistem harus menyatakannya, bukan mengarang.',
      'Bantuan koreksi glosarium memerlukan Plus. Edit manual tetap tersedia setelah paket berubah. Periksa nama, angka, tanggal dan konteks sebelum menerima usulan. Ringkasan dan tugas dapat berubah ketika transkrip diperbarui.',
      'Pembayaran langsung belum dibuka untuk beta. Bila memakai kunci API sendiri, kamu menanggung biaya dan mengikuti ketentuan penyedia pilihanmu.',
    ],
  ],
  [
    'Data dan privasi',
    [
      'Pemrosesan data diatur di Kebijakan Privasi. Kamu bisa mengekspor dan menghapus datamu kapan saja.',
      'Konten yang kamu upload tetap milikmu. Kamu memberi kami izin terbatas untuk memprosesnya hanya untuk menjalankan layanan untukmu.',
    ],
  ],
  [
    'Penghentian layanan',
    [
      'Jika proyek dihentikan, kamu akan diberi pemberitahuan dan waktu untuk mengekspor data.',
      'Kamu bisa berhenti kapan saja dengan menghapus akunmu dari Pengaturan.',
    ],
  ],
];

export default function TermsPage() {
  return (
    <>
      <PublicHeader />
      <main id="konten" tabIndex={-1} className="reading">
        <h1>{metadata.title as string}</h1>
        <p className="muted">
          Dengan membuat akun, kamu menyetujui ketentuan berikut dan kebijakan privasi Recaps.
        </p>
        <div className="reader">
          <nav aria-label="Daftar isi">
            {SECTIONS.map(([title], i) => (
              <a key={title} href={'#bagian-' + i}>
                {title}
              </a>
            ))}
          </nav>
          <article>
            {SECTIONS.map(([title, paras], i) => (
              <section id={'bagian-' + i} key={title}>
                <h2>{title}</h2>
                {paras.map((p) => (
                  <p key={p}>{p}</p>
                ))}
              </section>
            ))}
            <Link className="text-action" href="/privacy">
              Kebijakan privasi
            </Link>
          </article>
        </div>
      </main>
      <PublicFooter />
    </>
  );
}
