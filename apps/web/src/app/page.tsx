import Link from 'next/link';
import { ArrowRight, AudioLines, Check, Plus } from 'lucide-react';
import { PublicHeader, PublicFooter } from '@/components/chrome';
import { Friend } from '@/components/Cast';
import { RoomDemo } from '@/components/RoomDemo';
import { Team } from '@/components/Team';
import { Soundscape } from '@/components/LandingArt';
import { HeroSources } from '@/components/HeroSources';
import { HeroLaser } from '@/components/HeroLaser';
import { LandingMotion } from '@/components/LandingMotion';
import { StorageComparison } from '@/components/StorageComparison';
import './landing.css';

const faq = [
  [
    'Perlu kartu kredit untuk mencoba?',
    'Cukup buat akun gratis. Kamu bisa melihat sisa menit transkripsi dan kuota pertanyaan di halaman Pemakaian.',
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
    'Di browser desktop, bagikan audio tab Google Meet, Zoom, atau Microsoft Teams. Untuk rapat tatap muka, pakai mikrofon. Dokumen referensi bisa berupa PDF, DOCX, TXT, atau Markdown. Simpan PowerPoint dan Excel sebagai PDF dulu.',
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
        <section className="intro">
          <div className="lead">
            <h1>
              Kamu bicara.
              <br />
              <span>Recaps catat.</span>
            </h1>
            <HeroSources />
            <p>Baca transkrip dan tanya AI soal dokumen tim. Setelah rapat, cek ringkasan dan tugasmu.</p>
            <div className="intro-actions">
              <Link className="button ts-button primary" href="/register">
                Mulai gratis <ArrowRight />
              </Link>
              <a className="button secondary" href="#demo">
                <AudioLines /> Coba demo
              </a>
            </div>
          </div>
          <HeroLaser />
        </section>
        <div className="preview-wrap" id="demo">
          <div className="demo-prism" aria-hidden="true" />
          <RoomDemo />
        </div>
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
              <p>Kuota transkripsi setiap bulan</p>
            </div>
            <div className="ticket-stub">
              <ul>
                <li>
                  <Check />
                  90 menit per rapat
                </li>
                <li>
                  <Check />
                  20 dokumen referensi
                </li>
                <li>
                  <Check />
                  50 pertanyaan AI per hari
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
          <Link className="button primary" href="/register">
            Mulai pakai Recaps <ArrowRight />
          </Link>
        </section>
      </LandingMotion>
      <PublicFooter />
      <Soundscape />
    </div>
  );
}
