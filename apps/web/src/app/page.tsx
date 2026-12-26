import Link from 'next/link';
import { ArrowRight, AudioLines, Check, Plus } from 'lucide-react';
import { PublicHeader, PublicFooter } from '@/components/chrome';
import { Friend } from '@/components/Cast';
import { RoomDemo } from '@/components/RoomDemo';
import { Team } from '@/components/Team';
import { Soundscape } from '@/components/LandingArt';
import { HeroLaser } from '@/components/HeroLaser';
import { LandingMotion } from '@/components/LandingMotion';
import { StorageComparison } from '@/components/StorageComparison';
import './landing.css';

const faq = [
  ['Bisa pakai kunci AI sendiri?', 'Bisa, di semua paket. Buka Pengaturan → Atur AI. Pilih penyedia untuk transkripsi atau untuk ringkasan dan tanya jawab. Kunci aktif selama ruang kerja terbuka di tab ini. Pemakaian mengikuti biaya penyedia dan tidak memotong kuota Recaps.'],
  ['Apakah rekaman saya langsung masuk cloud?', 'Di Mode Privat, catatan ada di browser ini. Untuk membuka salinan di perangkat lain, masuk dan buka Pengaturan → Salinan di cloud. Audio perlu dipilih terpisah dengan Plus.'],

  [
    'Perlu kartu kredit untuk mencoba?',
    'Tidak. Kamu bisa mulai tanpa akun di Mode Privat. Rekaman dan catatan tersimpan di browser ini. Untuk memakai layanan cloud Recaps, buat akun gratis.',
  ],
  [
    'Bagaimana kalau rapatnya campur dua bahasa?',
    'Pilih bahasa otomatis untuk percakapan dalam bahasa Indonesia dan Inggris. Periksa lagi ejaan nama dan istilah teknis di transkrip.',
  ],
  [
    'Bisa tanya AI sebelum rapat selesai?',
    'Bisa. Di mode Cloud, tunggu beberapa kalimat muncul di transkrip, lalu ketik pertanyaanmu. Aktifkan referensi untuk membandingkan isi rapat dengan dokumen yang sudah diindeks.',
  ],
  [
    'Bagaimana cara memeriksa jawaban AI?',
    'Buka penanda waktu atau nama dokumen di bawah jawaban untuk membaca sumbernya. AI bisa keliru, jadi periksa kutipannya sebelum mengambil keputusan.',
  ],
  [
    'Aplikasi dan dokumen apa yang bisa dipakai?',
    'Di browser desktop, bagikan audio tab Google Meet, Zoom, atau Microsoft Teams. Untuk rapat tatap muka, pakai mikrofon. Kamu bisa mengunggah dokumen Microsoft Word (DOCX), PDF, TXT, atau Markdown. Simpan presentasi Microsoft PowerPoint dan lembar kerja Microsoft Excel sebagai PDF dulu.',
  ],
  [
    'Bisa merekam lewat HP?',
    'Kamu bisa memakai mikrofon di browser yang mendukung perekaman atau mengunggah rekaman dari HP. Untuk berbagi audio tab, gunakan browser desktop yang mendukungnya.',
  ],
];

export default function Landing() {
  return (
    <div className="landing">
      <PublicHeader />
      <LandingMotion>
        <HeroLaser demo={<RoomDemo />}>
          <section className="intro">
            <div className="lead">
              <h1>
                Kamu bicara.
                <br />
                <span>Recaps catat.</span>
              </h1>
              <p>Baca transkrip dan tanya AI soal dokumen tim. Setelah rapat, cek ringkasan dan tugasmu.</p>
              <div className="intro-actions">
                <Link className="button ts-button primary" href="/app">
                  Mulai tanpa akun <ArrowRight />
                </Link>
                <a className="button secondary" href="#demo">
                  <AudioLines /> Coba demo
                </a>
              </div>
            </div>
          </section>
        </HeroLaser>
        <section className="editorial" id="fitur">
          <div className="section-copy">
            <h2>Satu tim, banyak suara.</h2>
            <p>Lihat contoh pertanyaan untuk wawancara, kuliah, dan rapat tim.</p>
          </div>
          <Team />
        </section>
        <section className="plan" id="paket">
          <div className="ticket">
            <div className="ticket-main">
              <h2>Paket gratis</h2>
              <p>
                <strong>300</strong> menit
              </p>
              <p>Sekali setelah verifikasi email</p>
            </div>
            <div className="ticket-stub">
              <ul>
                <li>
                  <Check />
                  Kunci AI sendiri tanpa akun
                </li>
                <li>
                  <Check />
                  20 salinan teks dengan akun
                </li>
                <li>
                  <Check />
                  50 permintaan AI per akun Gratis
                </li>
              </ul>
              <Link href="/register" className="button primary">
                Buat akun gratis <ArrowRight />
              </Link>
              <Link href="/pricing" className="compare-plans">
                Bandingkan paket
              </Link>
            </div>
          </div>
        </section>
        <section className="privacy-options" id="privasi">
          <h2>Di mana catatanmu disimpan?</h2>
          <StorageComparison />
        </section>
        <section className="questions" id="faq">
          <h2>Pertanyaan umum</h2>
          <div>
            {faq.map(([q, a]) => (
              <details key={q}>
                <summary>
                  {q}
                  <Plus />
                </summary>
                <p>{a}</p>
              </details>
            ))}
          </div>
        </section>
        <section className="farewell">
          <div className="friends" aria-hidden="true">
            {[1, 2, 3, 0].map((i) => (
              <Friend key={i} index={i} size={144} />
            ))}
          </div>
          <h2>Ketemu di rapat.</h2>
          <Link className="button primary" href="/app">
            Mulai pakai Recaps <ArrowRight />
          </Link>
        </section>
      </LandingMotion>
      <PublicFooter />
      <Soundscape />
    </div>
  );
}
