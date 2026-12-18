# Kebijakan Privasi Recaps

_Terakhir diperbarui: 19 Desember 2026. Recaps adalah proyek yang
masih dikembangkan untuk lingkaran kecil pengguna. Kami terbuka soal
bagaimana datamu diproses._

> **Catatan operator (wajib diisi sebelum dibuka ke publik):** ganti
> placeholder `[NAMA PENYEDIA LLM]` dan `[KONTAK OPERATOR]` di bawah
> dengan nama penyedia LLM yang benar-benar dipakai beserta tautan
> kebijakan retensi/training-nya, dan kanal kontak yang aktif.
> Pertimbangkan tinjauan orang yang paham hukum, termasuk UU
> Pelindungan Data Pribadi (UU PDP), sebelum dibuka ke publik luas.

## Data yang kami simpan

- Akun: email, hash kata sandi (atau ID Google bila login Google),
  paket, pengaturan mode dan retensi, profil konteks yang kamu tulis.
- Rapat mode Cloud: audio (sementara, lihat retensi), transkrip,
  ringkasan, action items, indeks pencarian (embedding) dari transkrip.
- Knowledge base: dokumen yang kamu unggah dan indeksnya.
- Pemakaian: menit transkripsi, token LLM, pertanyaan dan jawaban AI
  beserta sitasinya (untuk riwayat dan perbaikan kualitas), log teknis
  tanpa isi transkrip.

## Dua mode

- **Mode Cloud:** audio diproses di server kami. Data dienkripsi saat
  transit (TLS) dan saat disimpan. Potongan transkrip dan konteks yang
  relevan dikirim ke **[NAMA PENYEDIA LLM]** untuk membuat ringkasan
  dan jawaban. Kami tidak mengklaim mode ini "privacy-first".
- **Mode Privat:** transkrip dan tanya jawab berjalan lokal di
  browsermu; data disimpan di IndexedDB perangkatmu dan tidak dikirim
  ke server kami — kecuali kamu secara eksplisit memilih jawaban AI
  cloud untuk satu pertanyaan, yang mengirim hanya potongan teks yang
  relevan ke **[NAMA PENYEDIA LLM]**.

## Retensi dan penghapusan

- Audio dihapus otomatis setelah transkrip selesai (default). Kamu
  bisa memilih menyimpan lebih lama di Pengaturan (maks. sesuai paket).
- Audio tidak ikut dicadangkan dalam backup kami.
- Kamu bisa mengekspor dan menghapus semua datamu kapan saja dari
  Pengaturan. Penghapusan membersihkan audio, transkrip, dokumen, dan
  indeks; salinan dalam backup lama hilang mengikuti retensi backup
  (maksimal 30 hari).
- Data pengguna tidak dipakai untuk melatih model, kecuali kamu
  memberi persetujuan (opt-in) eksplisit yang terpisah.

## Pihak ketiga

- **[NAMA PENYEDIA LLM]** — menerima potongan transkrip/konteks untuk
  ringkasan dan jawaban. Kebijakan retensi dan training penyedia:
  [tautan wajib diisi operator].
- Penyedia object storage dan email transaksional yang dipakai
  operator: [isi operator].
- Pembayaran (bila aktif) memakai mode sandbox/test; tidak ada uang
  asli yang ditagih pada tahap ini.

## Persetujuan perekaman

Kamu bertanggung jawab memberi tahu dan mendapat persetujuan peserta
rapat sebelum merekam. Recaps menampilkan banner persetujuan dan
indikator rekaman di setiap sesi, dan tidak pernah merekam diam-diam:
deteksi rapat di extension hanya menawarkan, auto-start hanya bila
kamu mengaktifkannya per domain.

## Hakmu (UU PDP)

Sesuai UU Pelindungan Data Pribadi, kamu berhak mengakses, memperbaiki,
menghapus, dan membatasi pemrosesan data pribadimu, serta menarik
persetujuan. Gunakan tombol ekspor/hapus di Pengaturan atau hubungi
**[KONTAK OPERATOR]**.

## Perubahan kebijakan

Perubahan material diumumkan lewat aplikasi/email sebelum berlaku.
Jika proyek dihentikan, pengguna diberi pemberitahuan dan waktu untuk
mengekspor data.
