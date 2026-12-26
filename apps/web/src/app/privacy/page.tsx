import type { Metadata } from 'next';
import Link from 'next/link';
import { PublicFooter, PublicHeader } from '@/components/chrome';

export const metadata: Metadata = { title: 'Kebijakan Privasi' };

const SECTIONS: [string, string[]][] = [
  [
    'Data yang kami simpan',
    [
      'Data akun meliputi email, hash kata sandi jika digunakan, paket, dan pengaturan.',
      'Untuk rapat Cloud, kami menyimpan audio sementara, transkrip, indeks pencarian, ringkasan, tugas, pertanyaan, jawaban dan sumber kutipan.',
      'Edit manual dan koreksi menyimpan teks sebelum dan sesudah perubahan. Bantuan koreksi Plus memakai glosarium pribadi di akun Cloud. Usulan harus kamu tinjau sebelum mengubah transkrip resmi.',
      'Dokumen, catatan, indeks dan profil konteks yang kamu tambahkan juga disimpan di akunmu.',
      'Penghitungan kuota memakai durasi, jumlah pertanyaan, dan pemakaian token. Riwayat tanya jawab di akun terpisah dari log teknis aplikasi.',
    ],
  ],
  [
    'Bagaimana data diproses (mode Cloud)',
    [
      'Audio diunggah ke penyimpanan objek privat dan diproses di server kami untuk transkripsi dan ringkasan.',
      'Jika AI Cloud eksternal diaktifkan, pertanyaan, bagian transkrip dan konteks terkait dapat dikirim ke penyedia AI. Penyedia, lokasi pemrosesan dan ketentuan penyimpanan harus dijelaskan sebelum fitur tersebut digunakan. Koreksi glosarium saat ini diproses di server Recaps tanpa mengirim teks ke LLM eksternal.',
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
      'Secara default audio rapat Cloud dijadwalkan untuk dihapus setelah pemrosesan berhasil. Jika memilih penyimpanan lebih lama, periksa jumlah hari di Pengaturan.',
      'Secara default transkrip tetap ada sampai kamu menghapusnya. Jika kamu memilih batas hari, pembersihan berkala dihitung sejak rapat dibuat dan mencakup transkrip, usulan, riwayat koreksi, indeks, ringkasan, tugas dan tanya jawab rapat. Judul rapat dan glosarium akun terpisah.',
      'Dari Pengaturan kamu dapat mengekspor data akun, menghapus data Cloud atau menutup akun. Hapus data lokal pada setiap perangkat secara terpisah. Salinan cadangan terenkripsi dapat bertahan sampai siklus retensi berakhir. Batas waktu cadangan harus ditetapkan sebelum undangan beta.',
      'Jika proyek ini dihentikan, kamu akan diberi pemberitahuan dan waktu untuk mengekspor data.',
    ],
  ],
  [
    'Keamanan',
    [
      'Akses Cloud memerlukan HTTPS dan penyimpanan privat. Kata sandi disimpan sebagai hash. Jangan membagikan token sesi, kunci API atau token ekstensi.',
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
