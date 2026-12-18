import type { Metadata } from 'next';
import Link from 'next/link';
import { PublicFooter, PublicHeader } from '@/components/chrome';

export const metadata: Metadata = { title: 'Kebijakan Privasi' };

const SECTIONS: [string, string[]][] = [
  ['Data yang kami simpan', [
    'Akun: alamat email, hash kata sandi (atau identitas Google bila kamu masuk dengan Google), paket, dan pengaturanmu.',
    'Rapat mode Cloud: audio (sementara), transkrip, ringkasan, action items, dan indeks pencarian dari transkrip.',
    'Knowledge base: dokumen dan catatan yang kamu upload, beserta indeks pencariannya, dan profil konteks yang kamu tulis.',
    'Log pemakaian: jumlah menit transkripsi, pertanyaan, dan token, untuk kuota dan pengendalian biaya. Isi transkrip dan pertanyaan tidak ditulis ke log aplikasi.',
  ]],
  ['Bagaimana data diproses (mode Cloud)', [
    'Audio diunggah ke penyimpanan objek privat dan diproses di server kami untuk transkripsi dan ringkasan.',
    'Untuk menjawab pertanyaan dan membuat ringkasan, potongan transkrip dan konteks yang relevan dikirim ke penyedia AI (LLM) yang kami pakai. Kami memilih penyedia yang tidak memakai data pelanggan untuk melatih model, dan nama penyedianya akan kami cantumkan di halaman ini sebelum dibuka ke publik luas.',
    'Data pengguna tidak dipakai untuk melatih model, kecuali kamu memberi opt-in eksplisit yang terpisah.',
  ]],
  ['Mode Privat', [
    'Di mode Privat, audio dan transkrip disimpan di IndexedDB di browsermu dan transkripsi serta tanya jawab lokal berjalan di perangkatmu. Tidak ada audio atau transkrip yang keluar dari perangkat untuk mode lokal penuh.',
    'Jika kamu memilih “Jawab AI cloud” untuk satu pertanyaan, hanya potongan teks yang relevan yang dikirim, setelah konfirmasi eksplisit darimu.',
    'Data mode Privat tidak tersinkron antar perangkat. Menghapus data situs di browser akan menghapusnya.',
  ]],
  ['Retensi dan penghapusan', [
    'Audio dihapus otomatis setelah transkrip selesai, kecuali kamu mengubah pengaturannya (misalnya simpan 30 hari).',
    'Kamu bisa mengekspor semua datamu dan menghapus semua data atau akunmu kapan saja dari Pengaturan. Penghapusan juga membersihkan indeks pencarian; salinan cadangan dibersihkan dalam jangka waktu yang dinyatakan (maksimal 30 hari).',
    'Jika proyek ini dihentikan, kamu akan diberi pemberitahuan dan waktu untuk mengekspor data.',
  ]],
  ['Keamanan', [
    'Data dienkripsi saat transit (TLS) dan saat disimpan di disk serta penyimpanan objek. Kata sandi di-hash dengan argon2id; token sesi dan token extension hanya disimpan dalam bentuk hash.',
    'Semua query data dibatasi per pengguna, dan ada tes otomatis untuk memastikan data antar pengguna tidak bocor.',
  ]],
  ['Persetujuan perekaman', [
    'Kamu bertanggung jawab memberi tahu dan mendapat persetujuan peserta rapat sebelum merekam. Recaps menampilkan banner persetujuan dan indikator rekaman di setiap sesi, dan tidak melakukan perekaman diam-diam.',
  ]],
  ['Hakmu dan kontak', [
    'Kamu berhak mengakses, mengoreksi, mengekspor, dan menghapus datamu. Untuk permintaan terkait data pribadi (termasuk menurut UU Pelindungan Data Pribadi), hubungi kami lewat tautan Kontak di footer.',
    'Recaps adalah proyek yang masih dikembangkan. Kebijakan ini akan ditinjau lagi, termasuk oleh orang yang paham hukum, sebelum dibuka ke publik luas. Perubahan penting akan diumumkan di halaman ini.',
  ]],
];

export default function PrivacyPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-12 sm:px-6">
        <h1 className="text-3xl font-bold">Kebijakan Privasi</h1>
        <p className="mt-3 text-zinc-600 dark:text-zinc-300">
          Ditulis dengan bahasa yang mudah dipahami. Ringkasnya: kami menyimpan data yang dibutuhkan
          untuk menjalankan Recaps, terbuka soal pemrosesannya, dan kamu bisa menghapusnya kapan saja.
        </p>
        {SECTIONS.map(([title, paras]) => (
          <section key={title} className="mt-8">
            <h2 className="text-xl font-semibold">{title}</h2>
            {paras.map((p) => (
              <p key={p.slice(0, 40)} className="mt-2 leading-relaxed text-zinc-700 dark:text-zinc-200">{p}</p>
            ))}
          </section>
        ))}
        <p className="mt-10 text-sm">
          Lihat juga <Link href="/terms" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Syarat Layanan</Link>.
        </p>
      </main>
      <PublicFooter />
    </div>
  );
}
