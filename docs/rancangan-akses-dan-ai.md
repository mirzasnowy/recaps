# Recaps tanpa akun, BYOK, dan Plus

Ruang kerja dibuka dari `/app`. Tombol **Mulai tanpa akun** membuka penyimpanan di browser. Setelah masuk, pengguna bisa memilih **Perangkat ini** atau **Cloud Recaps** di Rapat saya.

## Mulai dari satu rapat

Pengguna bisa merekam, membuka file, atau menempel transkrip. Sesi lama muncul saat browser yang sama dibuka kembali. Login dan pendaftaran tersedia kapan saja. Masuk tidak memindahkan arsip lokal.

Tempat menyimpan rapat dan layanan yang mengolahnya dipilih terpisah. Contohnya, pengguna bisa menyimpan catatan di perangkat sambil memakai AI Recaps untuk merangkum transkrip.

| Kemampuan | Tanpa akun | Gratis dengan akun | Plus |
| --- | --- | --- | --- |
| Rekam, buka file, edit, cari, ekspor | Ya | Ya | Ya |
| Penyimpanan awal | Browser ini | Browser ini | Browser ini |
| Ringkasan dan pencarian kutipan lokal dari teks | Ya | Ya | Ya |
| API key sendiri (BYOK) dan endpoint kustom | Ya | Ya | Ya |
| AI yang dibayar Recaps | Tidak | Kredit perkenalan sekali setelah verifikasi | Kuota transkripsi bulanan dan permintaan teks harian |
| Salinan manual untuk catatan dan transkrip | Tidak | Terbatas, atas pilihan pengguna | Kapasitas lebih besar |
| Salinan manual untuk audio asli | Tidak | Tidak | Pilihan terpisah dengan batas ruang |

Gratis tetap berguna tanpa key. Akun Gratis dapat menyalin teks antarperangkat. Plus cocok untuk pengguna yang ingin langsung memakai transkripsi dan AI tanpa mengurus key. Pengguna Plus juga boleh memakai BYOK tanpa mengurangi kuota AI Recaps. Enterprise tetap dalam rencana.

## Mode Privat dan kunci sendiri

Pilih **AI & salinan** di Mode Privat atau buka **Pengaturan → Atur AI**.

- **Transkripsi rekaman** menerima input manual, Whisper di perangkat, OpenAI, Groq, atau server kompatibel dengan API transkripsi OpenAI. Pengenalan suara bawaan browser bersifat opsional dan bisa mengirim suara ke layanan browser.
- **Ringkasan dan tanya jawab** mendukung pemilihan kutipan lokal, AI Recaps jika tersedia, OpenAI, Groq, Gemini, Anthropic, OpenRouter, Ollama, dan server kompatibel dengan Chat Completions. Penyedia harus menerima permintaan dari browser pengguna. Ekstraksi lokal bekerja dari teks.
- Nama penyedia, model, dan alamat disimpan di browser. Kunci hanya aktif selama ruang kerja terbuka di tab itu. Setelah memuat ulang, masukkan lagi kunci. Tes koneksi meminta daftar model tanpa materi rapat.
- Sebelum pengguna mengonfirmasi, periksa tujuan dan jenis data. Transkripsi mengirim rekaman. Ringkasan mengirim seluruh transkrip. Tanya jawab mengirim pertanyaan dan kutipan terpilih. Penyedia BYOK menagih sesuai akun pengguna.
- Pengaturan ini berlaku di Mode Privat. Rekam dan unggah di cloud memakai layanan Recaps. Mode Privat menyimpan sesi di IndexedDB, yang dapat diakses pengguna lain di profil browser yang sama. Ekspor JSON dan unduh audio secara terpisah sebelum menghapus data situs.

## Whisper di perangkat

Pilih **Transkripsi rekaman → Whisper di perangkat → Unduh model** dengan koneksi internet. Recaps menyimpan [Whisper Tiny multibahasa](https://huggingface.co/onnx-community/whisper-tiny/tree/ff4177021cc41f7db950912b73ea4fdf7d01d8e7) dan runtime di Cache Storage browser, sekitar 66 MB. Pengunduhan menghubungi Hugging Face. Gunakan profil browser dan alamat situs yang sama untuk memanfaatkan cache. **Hapus model** mengosongkan cache model tanpa menghapus rapat.

Pilih file atau selesaikan rekaman di Mode Privat. Pilih bahasa lalu **Transkripsi di perangkat**. Browser mendekode audio ke 16 kHz, lalu menjalankan inferensi CPU dengan WebAssembly di Web Worker. Ketersediaan memori, dukungan format dan kecepatan perangkat memengaruhi hasil. Gunakan laptop untuk rekaman panjang. Pembersihan cache atau penghapusan data situs bisa mengharuskan unduhan ulang.

Untuk QA lokal, jalankan `npm run test:preview` dengan `CHECK_LOCAL_WHISPER=1` dan `RECAPS_SAMPLE_WAV` berisi jalur ke rekaman uji bahasa Inggris. Tes mengunduh berkas publik, memutus koneksi sebelum inferensi, memeriksa isi transkrip dan menghapus model.

## Batas penggunaan

Akun Gratis baru yang terverifikasi mendapat 300 menit dan 50 permintaan AI Recaps satu kali. Akun Gratis lama yang tidak memakai kredit perkenalan mengikuti kuota sebelumnya. Plus menyediakan 1.500 menit per bulan dan 500 permintaan per hari. BYOK tidak memakai kuota Recaps.

Di **Pengaturan → Salinan di cloud**, pilih catatan, periksa daftar, lalu konfirmasi. Perubahan berikutnya perlu ditransfer lagi. Penghapusan lokal dan penghapusan salinan cloud merupakan tindakan terpisah.

| Paket | Catatan | Total teks | Rekaman salinan |
| --- | ---: | ---: | --- |
| Gratis | 20 | 10 MB | Tetap di perangkat |
| Plus | 200 | 100 MB | Maksimal 25 MB per berkas dan 1 GB total |

## Pemeriksaan sebelum rilis

Gunakan alur pratinjau dengan berkas WAV yang telah disiapkan melalui `RECAPS_SAMPLE_WAV` untuk menguji unggah dan WebSocket dengan model Whisper lokal. Periksa juga pengiriman email verifikasi, izin browser untuk penyedia BYOK, pembayaran, penghapusan, dan pemulihan cadangan di lingkungan staging dengan konfigurasi layanan yang sebenarnya.
