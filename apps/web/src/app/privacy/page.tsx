import type { Metadata } from 'next';
import Link from 'next/link';
import { PublicFooter, PublicHeader } from '@/components/chrome';

export const metadata: Metadata = { title: 'Kebijakan Privasi' };

const SECTIONS: [string, string[]][] = [
  [
    'Data yang kami simpan',
    [
      'Akun: alamat email, hash kata sandi (atau identitas Google bila kamu masuk dengan Google), paket, dan pengaturanmu.',
      'Rapat mode Cloud: audio (sementara), transkrip, ringkasan, action items, dan indeks pencarian dari transkrip.',
      'Knowledge base: dokumen dan catatan yang kamu upload, beserta indeks pencariannya, dan profil konteks yang kamu tulis.',
      'Log pemakaian: jumlah menit transkripsi, pertanyaan, dan token, untuk kuota dan pengendalian biaya. Isi transkrip dan pertanyaan tidak ditulis ke log aplikasi.',
    ],
  ],
  [
    'Bagaimana data diproses (mode Cloud)',
    [
      'Audio diunggah ke penyimpanan objek privat dan diproses di server kami untuk transkripsi dan ringkasan.',
      'Untuk menjawab pertanyaan dan membuat ringkasan, potongan transkrip dan konteks yang relevan dikirim ke penyedia AI (LLM) yang kami pakai. Kami memilih penyedia yang tidak memakai data pelanggan untuk melatih model, dan nama penyedianya akan kami cantumkan di halaman ini sebelum dibuka ke publik luas.',
      'Data pengguna tidak dipakai untuk melatih model, kecuali kamu memberi opt-in eksplisit yang terpisah.',
    ],
  ],
  [
    'Mode Privat',
    [
      'Audio dan transkrip privat tersimpan di IndexedDB. Orang lain yang menggunakan profil browser yang sama bisa membukanya.',
      'Jika kamu memilih Whisper di perangkat, browser mengunduh model dari Hugging Face dan menyimpannya di cache. Transkripsi berlangsung di perangkat tanpa mengunggah audio. Kamu bisa menghapus model lewat Pengaturan → Atur AI.',
      'Fitur teks langsung dari browser dapat mengirim audio ke layanan pengenalan suara lain. Biarkan nonaktif untuk merekam tanpa layanan itu.',
      'Jika kamu memilih layanan eksternal dan menyetujui pengiriman, browser mengirim audio untuk transkripsi, transkrip untuk ringkasan, atau pertanyaan dan kutipan untuk jawaban. Kunci sendiri digunakan langsung dari browser ke penyedia pilihanmu dan tidak disinkronkan.',
      'Masuk tidak otomatis mengunggah arsip lokal. Salinan teks dan audio yang sengaja disimpan di cloud tetap ada sampai kamu menghapusnya. Menghapus data situs menghapus versi di browser saja.',
    ],
  ],
  [
    'Retensi dan penghapusan',
    [
      'Audio rapat yang diproses di ruang Cloud dihapus otomatis setelah transkrip selesai, kecuali kamu mengubah pengaturannya (misalnya simpan 30 hari).',
      'Kamu bisa mengekspor semua datamu dan menghapus semua data atau akunmu kapan saja dari Pengaturan. Penghapusan juga membersihkan indeks pencarian; salinan cadangan dibersihkan dalam jangka waktu yang dinyatakan (maksimal 30 hari).',
      'Jika proyek ini dihentikan, kamu akan diberi pemberitahuan dan waktu untuk mengekspor data.',
    ],
  ],
  [
    'Keamanan',
    [
      'Data dienkripsi saat transit (TLS) dan saat disimpan di disk serta penyimpanan objek. Kata sandi di-hash dengan argon2id; token sesi dan token extension hanya disimpan dalam bentuk hash.',
      'Semua query data dibatasi per pengguna, dan ada tes otomatis untuk memastikan data antar pengguna tidak bocor.',
    ],
  ],
  [
    'Persetujuan perekaman',
    [
      'Kamu bertanggung jawab memberi tahu dan mendapat persetujuan peserta rapat sebelum merekam. Recaps menampilkan banner persetujuan dan indikator rekaman di setiap sesi, dan tidak melakukan perekaman diam-diam.',
    ],
  ],
  [
    'Hakmu dan kontak',
    [
      'Kamu berhak mengakses, mengoreksi, mengekspor, dan menghapus datamu. Untuk mengelola data pribadi, buka Pengaturan di aplikasi.',
      'Recaps adalah proyek yang masih dikembangkan. Kebijakan ini akan ditinjau lagi, termasuk oleh orang yang paham hukum, sebelum dibuka ke publik luas. Perubahan penting akan diumumkan di halaman ini.',
    ],
  ],
];

export default function PrivacyPage() {
  return (
    <>
      <PublicHeader />
      <main id="konten" tabIndex={-1} className="reading">
        <h1>{metadata.title as string}</h1>
        <p className="muted">Cara Recaps menyimpan, memproses, dan menghapus data rapatmu.</p>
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
            <Link className="text-action" href="/terms">
              Syarat layanan
            </Link>
          </article>
        </div>
      </main>
      <PublicFooter />
    </>
  );
}
