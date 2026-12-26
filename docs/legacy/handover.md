# Serah terima

## Acuan 51 butir

Gunakan satu [checklist #43](checklist.md) untuk laporan beta. Dari 51 butir, 29 memiliki bukti dan 22 masih terbuka. Rincian per bagian adalah kode 9/14, Oracle 7/12, operasi 2/7, evaluasi 11/16 dan sesudah staging 0/2. Setiap bukti mencantumkan lingkup pengujiannya. Perubahan susunan pada [versi 41 butir](https://github.com/mirzasnowy/recaps/blob/287a8b95cc0f1bd9656a7e1046a730f34d0217ba/docs/legacy/checklist.md) mempertahankan seluruh kriteria lama. Selisih sembilan centang berasal dari bukti yang sebelumnya dirangkum atau tersimpan di PR terpisah.

### Bukti uji per lingkungan

- E5 privat, 26 Desember. Docker 29.1.3, Compose 2.40.3 dan Buildx 0.30.1. Checksum arsip sumber `45c9f0e` cocok. Build API dan web amd64, web 200 serta health API dan stream 200. Pengujian health memakai TestClient dengan konfigurasi dev. Pemeriksaan baru tetap perlu mencocokkan identitas host.
- Uji gabungan terdahulu memakai tree lokal `008cb6d` dari #23–26. Dua mount model hanya-baca dengan UID 10001, SQLite dan mode dev. Kueri dan 17 dokumen menghasilkan vektor satuan 384 dimensi. Whisper Small int8 memproses satu klip sintetis 4,335 detik dalam 2,654 dan 1,762 detik. Pendaftaran email ditolak 403. Hasil CI di bawah berlaku per PR. Tree lokal itu belum menjadi satu rilis.
- [Regresi RAG](../../apps/api/tests/test_rag_benchmark.py) pada `287a8b9` mengulang tiga tes Windows dengan SQLite, hashing-384, 42 soal sintetis dan jawaban ekstraktif. Hit@6 95,83%, kutipan valid literal 25/27 (92,59%), penolakan benar 100% dan recall klaim 91,67%. Dua celah tersisa pada jawaban parsial dan angka. Belum ada penilai semantik independen.
- [#33](https://github.com/mirzasnowy/recaps/issues/33) dan [#34](https://github.com/mirzasnowy/recaps/issues/34) ditutup sesuai cakupan latihan. [#42](https://github.com/mirzasnowy/recaps/pull/42) menguji enam rekaman Google FLEURS lokal. Pada regresi tujuh teks sintetis `e9de4ef`, dua dari enam usulan salah. Penerimaan pengguna, koreksi semantik dan konflik antarperangkat fisik masih terbuka.

## Rekonsiliasi 27 Desember 2026

**Staging #22 masih 2/7.** Pemeriksaan OCI sekitar 00.38 WIB menemukan satu E5 Flex aktif di Singapore, 2 OCPU, RAM 12 GB, boot 80 GB dan nol volume blok tambahan. SSH dari operator mengalami timeout. Sumber 14 permintaan operator di audit OCI belum cocok dengan aturan tunggal SSH /32. Dua daftar host lokal belum mengenali VM. Verifikasi identitas lewat OCI sebelum login. Satu sesi privat memerlukan pembatasan SSH ke IP operator, tunnel, data uji terisolasi, penghentian stack dan pemulihan aturan. Cek catatan izin terbaru sebelum bertindak.

Pemakaian Desember yang telah dilaporkan mencapai 12,8825 OCPU-jam dan 77,2956 GB-jam. COST mencatat Compute SGD 0,747699258944, Block Storage dan Object Storage SGD 0. CREDIT harian, bulanan dan ALLCREDIT bulanan kosong. API langganan dan ledger masing-masing mengembalikan 401 dan 404. Saldo promosi belum diketahui. Kedua bucket privat memakai versioning. Metadata state menunjukkan 51 versi, 207.547 byte, dua objek aktif. Backup memuat satu versi 2.513 byte. Isi belum diuji ulang. Trial aktif sampai 24 Januari 2027 pukul 06.59.59 WIB. Targetkan migrasi dan pemulihan sebelum tenggat E5 dan boot pada 20 Januari pukul 12.00 WIB. Penghapusan memerlukan izin.

[PR #43](https://github.com/mirzasnowy/recaps/pull/43) berbasis #41 `1e39eea`. [CI sebelumnya](https://github.com/mirzasnowy/recaps/actions/runs/51961865487) pada `eb82053` lulus 6/6 dengan 19/41. [Revisi sebelumnya](https://github.com/mirzasnowy/recaps/actions/runs/51984619036) `287a8b9` lulus 6/6 dan mencatat 20/41 sesudah verifikasi latihan B07. Lihat [hasil untuk head terbaru](https://github.com/mirzasnowy/recaps/pull/43/checks). #21 `efdcefa` tetap 18/41 dengan 9/9. #42 `53d201a` tetap 20/42 dengan 6/6. Semua hitungan terikat pada berkas dan SHA masing-masing. [Workflow #44](https://github.com/mirzasnowy/recaps/pull/44) `ae6e454` berbasis main `5d16445`, 7/7. Main belum memiliki checklist. Penghapusan branch otomatis dan CD main menahan merge. Gunakan panduan serta pemeriksa baca-saja dari #44.

### Latihan rollback terbatas

[PR #35](https://github.com/mirzasnowy/recaps/pull/35) `4e3d8f1`, CI 6/6, memuat [bukti #33](https://github.com/mirzasnowy/recaps/blob/4e3d8f14328835a38b93307687acd87250ff3627/docs/legacy/handover.md#latihan-rollback-b07-di-e5-26-desember-2026). API, stream dan worker E5 berpindah dari `45c9f0e` ke `a2e018b` lalu kembali. Checksum arsip cocok, backup sebelum migrasi pulih ke DB terpisah dan penanda skema berbeda pada salinan menghentikan rollback dengan kode 5. Setelah gangguan Redis, readiness 503 pulih ke 200. Skema sumber tetap 0007. Web memakai image awal. Empat detik terukur untuk satu pemulihan terbatas.

Perbandingan Git dari `45c9f0e` ke `eb82053` menunjukkan API, web, skrip backup, restore dan pemeriksaan rollback identik. Ketiga skrip juga identik pada `a2e018b`. Penguncian, migrasi yang mengubah skema, rollback web dan objek, serta pemulihan terjadwal luar host tetap perlu dibuktikan di staging.

### Pemetaan draf lokal

Nomor berikut menghubungkan 51 butir yang berasal dari draf root dengan 41 butir pada `287a8b9`. Gunakan kolom kiri untuk mencari bukti terkini. Dua index lama di `45c9f0e` memuat 25 dan 12 perubahan gabungan. Pertahankan keduanya beserta terjemahan dan rancangan operasi lokal. Verifikasi isi aplikasi pada masing-masing PR sebelum integrasi.

| Baris acuan | Baris pada `287a8b9` | Dasar keputusan |
| --- | --- | --- |
| 1–8, 11, 14 | 1–8, 10, 12 | Status sama, termasuk pemeriksaan #21 yang berlaku untuk `efdcefa`. |
| 9–10 | 9 | Latihan #35 terverifikasi. Syarat operasi lanjutan tercatat di B07 dan baris 23. |
| 12–13 | 11 | Build ARM64 lulus. Digest dan beban worker bersama stream di origin masih terbuka. |
| 15–19, 20 | 13–17, 18–19 | Bukti dasar sama. Satu butir A1 lokal merangkum pembuatan resource dan kegagalan alokasi. |
| 21–25, 26 | 20, 21 | Inventaris dan percobaan privat #23–26 belum membuktikan operasi permanen, migrasi, TLS atau seluruh alur. |
| 27–35 | 22–30 | Status sama. Pemulihan sintetis dan pesan TEST terbatas pada latihan masing-masing. |
| 36–37 | 5, 31 | Regresi RAG mengulang cakupan B10. Pengukuran ARM #32 dan #39 sintetis. Validasi independen dengan peserta tetap terbuka. |
| 38–42 | 31–35 | Status sama. Retensi, perangkat fisik dan confidence masih memerlukan bukti. |
| 43–45 | 33, 36 | #27 memeriksa API. #36 `016b3b4` memeriksa Edge dan PostgreSQL pada dua sesi dengan audio sintetis. Konflik dua perangkat belum diuji. |
| 46–47 | 37 | #30 dan #42 membuktikan revisi sitasi dan konfirmasi lokal pada cabang masing-masing. Kode API dan web berbeda di #43. |
| 48–51 | 38–41 | Hasil teks sintetis tetap terbatas. Evaluasi pengguna, observability lanjutan dan pilot menunggu bukti atau izin. |

Kluster 5, 7, 9, 12–14 dan 16 memperoleh bukti atau batas baru. Kluster 1–4, 6, 8, 10–11 dan 15 belum diuji ulang. Prioritas berikutnya adalah satu alur privat [#22](https://github.com/mirzasnowy/recaps/issues/22) dari login tertutup hingga penghapusan data uji. Untuk kualitas, [#37](https://github.com/mirzasnowy/recaps/issues/37) masih memerlukan percakapan campuran manusia dan pengukuran ARM.

## Audit 26 Desember 2026

**Progres 26 Desember 2026.** [#21](https://github.com/mirzasnowy/recaps/pull/21) `efdcefa` masih 18/41. Cabang dokumentasi ini berbasis [#41](https://github.com/mirzasnowy/recaps/pull/41) `1e39eea` dan mencatat pemeriksaan #21 sehingga menjadi 19/41. [#42](https://github.com/mirzasnowy/recaps/pull/42) `53d201a` berbasis #30 mencatat koreksi Plus sehingga menjadi 20/42. [CI #42](https://github.com/mirzasnowy/recaps/pull/42/checks). Draf root berisi kedua bukti dan berubah dari 27/51 menjadi 29/51. Perbedaan jumlah berasal dari rincian bukti lokal. Semua angka berlaku untuk revisi masing-masing.

**Tahan beta dan rilis.** [#21](https://github.com/mirzasnowy/recaps/pull/21) `efdcefa` OPEN, CLEAN, [CI](https://github.com/mirzasnowy/recaps/actions/runs/51957082264) dan [CodeQL](https://github.com/mirzasnowy/recaps/actions/runs/51957082136) 9/9 lulus. Cabang ini sudah memuat `main` di `5d16445`. Selisih terhadap head lama `45c9f0e` hanya dua baris README. Semua PR produk di bawah masih terbuka dan memuat basisnya. CI berlaku per SHA. Belum ada hasil untuk satu kandidat gabungan.

| PR | Head | Basis | Lingkup | CI | Checklist di head |
|---|---|---|---|---|---|
| [#23](https://github.com/mirzasnowy/recaps/pull/23) | `046b45d` | #21 | ONNX | 6/6 | 18/41 |
| [#24](https://github.com/mirzasnowy/recaps/pull/24) | `6326eec` | #21 | Readiness | 6/6 | 18/41 |
| [#25](https://github.com/mirzasnowy/recaps/pull/25) | `262ddcb` | #21 | Pendaftaran | 6/6 | 18/41 |
| [#26](https://github.com/mirzasnowy/recaps/pull/26) | `78c8d6d` | #21 | Mount privat | 6/6 | 18/41 |
| [#27](https://github.com/mirzasnowy/recaps/pull/27) | `82ad6e0` | #21 | Dua koreksi Plus | 6/6 | 19/42 |
| [#30](https://github.com/mirzasnowy/recaps/pull/30) | `992913a` | #21 | Versi sitasi | 6/6 | 19/42 |
| [#32](https://github.com/mirzasnowy/recaps/pull/32) | `9a5a498` | #21 | Evaluasi Base ARM | 6/6 | 18/42 |
| [#35](https://github.com/mirzasnowy/recaps/pull/35) | `4e3d8f1` | #21 | Latihan rollback E5 | 6/6 | 19/42 |
| [#36](https://github.com/mirzasnowy/recaps/pull/36) | `016b3b4` | #21 | Latihan Plus | 6/6 | 19/42 |
| [#39](https://github.com/mirzasnowy/recaps/pull/39) | `c791cbc` | #32 | Evaluasi Small ARM | 6/6 | 19/42 |
| [#40](https://github.com/mirzasnowy/recaps/pull/40) | `78e8887` | #39 | Deteksi bahasa opsional | [6/6](https://github.com/mirzasnowy/recaps/actions/runs/51958203104) | 19/42 |

**Cara membaca progres.** Hitung tugas selesai dibagi semua baris tugas di `docs/legacy/checklist.md` pada SHA yang sama. [#21](https://github.com/mirzasnowy/recaps/blob/efdcefa1cab75d108a9faccd189422293321fca5/docs/legacy/checklist.md) berisi 18/41. [#39](https://github.com/mirzasnowy/recaps/blob/c791cbc966aaa517725fb6884015429f7db30ae3/docs/legacy/checklist.md) berisi 19/42 karena mencentang pengukuran Base yang terbuka di #32. #40 mewarisi hitungan itu. #27, #30, #35 dan #36 masing-masing menambahkan bukti berbeda. Jangan jumlahkan antarcabang. [Issue #22](https://github.com/mirzasnowy/recaps/issues/22) memiliki daftar staging sendiri (2/7).

**Periksa lagi setiap kali head berubah.** Buka [PR aktif](https://github.com/mirzasnowy/recaps/pulls) atau jalankan `gh pr list --limit 100 --json number,baseRefName,headRefName,headRefOid,mergeStateStatus` dan `gh pr checks NOMOR`. Setelah fetch, periksa `git merge-base --is-ancestor origin/BASE HEAD_SHA` untuk setiap pasangan. Kode keluar 0 membuktikan cabang sudah memuat basis. Tiga pembaruan Dependabot tetap gagal meski sudah sinkron. Docker #5 tidak menemukan paket ONNX Runtime untuk Python 3.15. Web #14 melaporkan TS2882 pada impor globals.css dan #16 konflik dependensi ESLint. Docker #14 dan #16 juga gagal. Tinjau setiap upgrade terpisah.

### Prioritas ASR

[Job #39](https://github.com/mirzasnowy/recaps/actions/runs/51957183446/job/160642054511) `c791cbc` selesai. Whisper Small CPU int8, ARM64 native. Angka di tiap sel adalah galat/kata, WER dan RTF. Kedua kelompok memakai suara sintetis. #39 hanya mengukur model default.

| Kelompok | Indonesia | Inggris | Campuran |
|---|---|---|---|
| 10 panjang | 147/756 · 19,44% · 0,241 | 5/660 · 0,76% · 0,211 | 371/608 · 61,02% · 0,407 |
| 5 pendek | 4/35 · 11,43% · 0,457 | 0/15 · 0% · 0,544 | 33/49 · 67,35% · 0,372 |

[Run sebelumnya](https://github.com/mirzasnowy/recaps/actions/runs/51952245616/job/160626524985) di `6f7fdaa` mencatat 358/608 (58,88%) untuk campuran panjang. Hanya README berubah. Kedua run gagal target 35%. Variasi hasil perlu diukur ulang.

[PR #40](https://github.com/mirzasnowy/recaps/pull/40) `78e8887` menambahkan `ASR_MIXED_DETECTION` untuk unggahan mixed saja. Default mati. Windows, Small int8 dua thread, 12 rekaman manusia pertama dari masing-masing arsip dev [Google FLEURS](https://huggingface.co/datasets/google/fleurs) (CC BY 4.0). Audio mono 16 kHz, tiap rekaman diproses sendiri, normalisasi [WER](../../eval/asr/wer.py). Bandingkan dengan `6f7fdaa` pada sampel yang sama.

| Bahasa rekaman di mode mixed | WER awal | WER kandidat | RTF awal → kandidat |
|---|---|---|---|
| Indonesia | 43/202 (21,29%) | 43/202 (21,29%) | 0,444 → 0,458 |
| Inggris | 90/215 (41,86%) | 19/215 (8,84%) | 0,999 → 0,532 |

Ruff dan dua tes pemilihan bahasa lulus. Dua rekaman melalui fungsi aplikasi lokal dari reservasi, penyimpanan, konfirmasi, FFmpeg, worker inline hingga ringkasan ekstraktif, Q&A dengan satu sitasi per contoh, ekspor dan hapus lulus. SQLite dan embedding hashing. Belum melalui browser, login atau layanan cloud. [#37](https://github.com/mirzasnowy/recaps/issues/37) masih terbuka. Uji rekaman panjang berizin dengan pergantian bahasa dalam satu percakapan. Periksa nama, angka, bahasa keliru, waktu dan beban ARM sebelum mengaktifkan fitur. Live belum berubah.

### Pemeriksaan kandidat Community

**Berlaku hanya untuk [#21](https://github.com/mirzasnowy/recaps/pull/21) pada `efdcefa1cab75d108a9faccd189422293321fca5` terhadap main `5d16445`.** Diperiksa 26 Desember 2026. Ulangi sebelum merge jika basis atau head berubah, termasuk sesudah integrasi PR turunan. Pemeriksaan ini tidak menyetujui merge, staging atau rilis.

- [CI](https://github.com/mirzasnowy/recaps/actions/runs/51957082264) dan [CodeQL](https://github.com/mirzasnowy/recaps/actions/runs/51957082136) memakai head yang sama. Sembilan check lulus. [API PostgreSQL](https://github.com/mirzasnowy/recaps/actions/runs/51957082264/job/160641733411) menjalankan migrasi 0001–0007, turun sampai awal dan naik lagi. Restore ke DB terpisah dan pemeriksaan isi yang diubah dengan jumlah baris sama lulus.
- API memakai lock uv dengan instalasi frozen. Kedua npm ci lulus. Dependensi langsung web dan ekstensi cocok dengan lock masing-masing. Dari 477 entri web dan 72 ekstensi, enam tanpa integrity terpisah merupakan paket opsional bawaan Tailwind WASI yang sudah ada di main. Tiga lock Terraform menetapkan OCI 7.32.0. Upgrade Dependabot #5, #14 dan #16 yang gagal terpisah dari kandidat.
- Secret scanning GitHub aktif, nol peringatan terbuka saat pemeriksaan. Tinjauan jalur 321 berkas tidak menemukan state, plan, kunci, dump, rekaman atau direktori kerja lokal. Tidak ada tautan lampiran GitHub di isi PR, komentar atau review dan tidak ada artefak terunggah pada dua run. Dari 244 berkas dalam diff, 14 biner berupa tujuh PNG, enam WebP dan satu WOFF2. Format cocok. Tidak ditemukan penanda EXIF, XMP atau chunk teks PNG. Pemeriksaan metadata dan peringatan ini tidak menjamin seluruh isi bebas rahasia atau seluruh dependensi aman.

### Batas staging

Pemeriksaan baca-saja OCI pada 26 Desember mengonfirmasi satu E5 aktif dan satu boot volume. COST memuat penggunaan Compute. CREDIT harian dan bulanan tidak mengembalikan baris. Identitas host belum terkonfirmasi melalui berkas SSH tepercaya sehingga status Docker dan disk belum diperbarui. Tidak ada perubahan infrastruktur.

Satu E5 trial terpisah tercatat di #22. Latihan privat #33 dan #34 sudah selesai dan stack sementara dibersihkan. Dua email TEST dikonfirmasi pemilik. Izin sementara sudah terpakai. Belum ada staging permanen, uji gangguan origin, SMTP aplikasi, backup terjadwal luar host atau uji perangkat fisik. Setelah izin baru, verifikasi konfigurasi produksi, pendaftaran tertutup, bucket, TLS, unggah dan live hingga transkrip, Q&A, ringkasan, tugas, ekspor, retensi dan hapus. Uji rollback saat skema berubah. Saldo pasca-E5 belum terverifikasi. Target penghentian E5 dan boot 20 Januari 2027 pukul 12.00 WIB setelah verifikasi pemulihan dan izin. Jangan aktifkan retry A1 atau membuat VM kedua. DNS milik Luna.

## Posisi branch dan bukti

Branch `feat/community-screens`, [PR #21](https://github.com/mirzasnowy/recaps/pull/21) menuju `main`. Delapan pemeriksaan termasuk CodeQL lulus pada `e32f49c`. Untuk setiap revisi jalankan `gh pr view 21 --json state,headRefOid,mergeable` dan `gh pr checks 21`. Hasil lama hanya berlaku untuk SHA yang diuji.

**Acuan kerja** — [checklist closed beta](checklist.md). B05, B08 dan B12 telah berubah di `4c347e9` dan `db1185b`. B10 menahan jawaban sampai ada kutipan sumber (`740871a`), evaluator menolak data parsial (`be7a921`) dan kegagalan penghapusan bisa dicoba ulang (`40a4d48`). Staging tetap diperlukan. Sertakan migrasi 0004–0007. Pengujian Windows di `e9de4ef` menjalankan 125 tes API sukses dan satu dilewati. Edge lokal menjalankan tiga tes preview audio/dokumen, serta satu simulasi UI Plus/downgrade. Tiga tes preview diulang dan lulus pada `e32f49c` setelah pembaruan ranking. Empat tes Edge tambahan lulus untuk tamu tanpa API, simulasi layar ponsel, kegagalan unduh Whisper dan sinkronisasi eksplisit. Perangkat fisik belum diuji. Jangan ikutkan terjemahan lokal lain, ekspor sesi atau draft operasi tanpa peninjauan terpisah.

Untuk latihan pertama, jalankan [preview lokal](runbook.md#preview-lokal) lalu ikuti [unggahan Cloud](architecture.md#jejak-unggahan-cloud). Tes [Referensi](../../apps/web/tests/preview.spec.mjs) mencakup dokumen melampaui batas. Sebelumnya halaman menampilkan `document_limits` dan pesan sedang diindeks bersamaan. Perbaikan `7a0f35f` mengikuti status daftar dokumen dan menjelaskan cara membagi file.

| Permukaan | Uji terakhir yang diketahui |
|---|---|
| API | Di `apps/api`, `.\.venv\Scripts\ruff.exe check . --no-cache` dan `.\.venv\Scripts\python.exe -B -m pytest -o addopts= -q -p no:cacheprovider` lulus. Pada `40a4d48`, 116 tes lokal lulus memakai SQLite dan FakeASR. Satu tes Redis dilewati tanpa RECAPS_TEST_REDIS_URL. Ada peringatan deprekasi TestClient/httpx. |
| Web | Di `apps/web`, `npm.cmd run typecheck` dan `npm.cmd run lint` lulus. Edge lulus 11 tes preview dengan WAV sintetis termasuk unggah, WebSocket, dan batas dokumen. Tes Whisper offline terpisah lulus untuk file dan rekaman WebM. Unduhan model sempat timeout dan satu permintaan sesi terputus sebelum pengujian ulang berhasil. Lihat [perintah dan prasyarat](runbook.md#latihan-referensi). |
| Tencent | 168 respons sukses pada QA internal, 4 pengguna simulasi p95 27,6 ms (43,1 request/detik). FakeASR, belum ada pengukuran transkripsi, trafik publik atau kapasitas Oracle. Restore PostgreSQL sintetis memulihkan empat akun, empat rapat dan 12 segmen beserta kepemilikan dan teks. Satu run gagal karena CRLF, lalu berhasil dengan LF. Tes Postgres mengizinkan tepat 2 dari 12 reservasi biaya bersamaan pada batas dua permintaan. |
| Workflow | [CI](../../.github/workflows/ci.yml) membangun web/API/extension, menjalankan migrasi serta drill restore di Postgres dan Playwright. [CodeQL](../../.github/workflows/codeql.yml) analisis statis, bukan audit menyeluruh. [CD](../../.github/workflows/cd.yml) membatasi publikasi image lewat variabel repository dan tidak lagi melakukan deploy SSH. Deploy Oracle masih tertahan B07 dan B13. |

## Infrastruktur dan urutan lanjut

Setelah commit dokumentasi awal, perbaikan pertama B01 memisahkan parser dokumen
ke subprocess dan membatasi input, teks, halaman, ekspansi DOCX dan jumlah chunk.
`uv run pytest -q -p no:cacheprovider tests/test_document_limits.py` menjalankan
regresi khusus. Bagian audio kini memakai probe terbatas dan decode satu thread.
Ruff dan 76 tes API lokal lulus setelah perubahan. Jalankan
`uv run pytest -q -p no:cacheprovider tests/test_audio_limits.py` untuk WAV/WebM,
batas unduhan dan input yang ditolak. Batas proses Linux serta beban media nyata
masih perlu dibuktikan pada image ARM. B02 menambah migrasi `0004_upload_reservations`,
batas kapasitas, konfirmasi idempotent dan [timer cleanup](../../ops/recaps-uploads.timer).
Regresi lokal ada di [tes reservasi](../../apps/api/tests/test_upload_reservations.py).
Buktikan S3 dengan PUT kondisional dan signed length, cleanup, atomisitas Postgres
serta gangguan antrean di staging. URL yang terbit sebelum migrasi tidak punya
reservasi dan harus kedaluwarsa sebelum cutover. Inventaris lama secara baca-saja
sebelum cleanup manual. Periksa sisa B01–B13 sebagaimana dicatat
di [blockers](blockers.md). [Apply](oracle-terraform.md) sudah berjalan sebagian. Baca [hasil evaluasi](asr-evaluation.md) sebelum mengusulkan rilis.

### Pemulihan sintetis 26 Desember WIB

Drill operator satu kali dengan PostgreSQL 16 pgvector, Docker Windows tanpa jaringan, 500 baris sintetis dan satu baris baru sesudah pg_dump -Fc. AES-256-GCM dengan nonce acak dan kunci khusus tersimpan privat di laptop. Objek 2.513 byte dikirim terpisah ke bucket privat OCI serta direktori privat Tencent. Masing-masing diunduh kembali dan diverifikasi tag serta SHA-256 ciphertext dan dump. Prefiks checksum sama pada kedua tujuan, `8192effdf361` dan `ad9a4fe9e06d`. pg_restore ke dua DB baru, count, sum dan waktu snapshot cocok. OCI 3,596 detik dan Tencent 1,831 detik dari download sampai verifikasi lokal. Satu baris pascasnapshot tidak ikut. Ini tidak menetapkan RPO maksimum ataupun RTO layanan. Belum ada sumber DB Oracle, timer backup, pemulihan kunci saat laptop hilang, atau uji migrasi kandidat. Tidak ada data pengguna dalam drill.

### Urutan lanjut

1. Tencent Jakarta 2 vCPU/2 GB ditujukan untuk pemantauan eksternal, peringatan, status, backup sekunder terenkripsi dan tugas ringan. Menurut inventaris sesi terdahulu, Caddy dan NATS di sana milik layanan relay terpisah. Perlakukan port 80/443 sebagai milik relay. Inventaris bersihkan hanya stack QA terisolasi bila masih aktif dan disetujui. Jangan menyentuh proyek Compose relay.
2. Trial terverifikasi melalui Organizations sampai 24 Januari 2027 WIB. Jaringan, bucket privat, alarm budget dan monitor pendukung aktif. A1 gagal karena kapasitas. Domain hingga 25 Desember 2027 menurut pemilik.
3. Kerjakan [blocker](blockers.md) sesuai urutan B01–B13. Jalankan regresi dan perbarui status setelah bukti. Rilis berbayar serta cloud publik tetap tertutup.
4. Tahan operasi sampai izin baru. Verifikasi biaya, firewall, Docker, ARM native dan origin privat sebelum mengusulkan akses staging ke Luna.
5. Ulangi drill luar host dengan backup terjadwal, uji gangguan origin dan pemulihan, Grafana dan email, SMTP aplikasi, integrasi storage, penghapusan, evaluasi ARM dan biaya. Bukti sintetis Tencent di [observability](observability.md) tidak menutup pengujian staging. Jangan undang atau merge.
6. Jika akses operator lama tidak lagi dipercaya, cabut aksesnya dan rotasi deploy SSH, token extension, SMTP, kredensial storage, webhook Stripe, kunci LLM serta webhook monitoring yang pernah dibagikan. Kunci OCI yang ada dipertahankan untuk pekerjaan ini. Rotasi OCI hanya jika diperlukan dan disetujui. Invalidasi sesi terdampak dan periksa audit sumber.

Jangan commit file env/plan/state/backup, jangan memakai kredensial produksi untuk tes, jangan menurunkan migrasi atau memulihkan ke DB aktif otomatis, jangan memperluas kuota atau menerbitkan DNS sebelum persetujuan. Risiko terbesar saat ini ialah DoS parser/media dan penyimpanan, entitlement billing, serta biaya provider dan privasi. Rincian [keamanan](security.md).
