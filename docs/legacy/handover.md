# Serah terima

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

**Uji ARM #31.** Tambahkan `[arm-asr]` di judul PR sebelum dibuka untuk mengaktifkan [evaluasi](../../scripts/eval-arm-asr.sh) di runner publik. Model Base int8 dan 10 klip sintetis dari `synthetic_meetings.py`. Baca WER dan RTF per bahasa di log. Job hijau hanya membuktikan eksekusi. Uji peserta dan kapasitas origin tetap terpisah.

**Perbandingan #38.** [Run Base](https://github.com/mirzasnowy/recaps/actions/runs/51948710466/job/160615494675) di `4b08618` memberi RTF 0,119/0,073/0,201 untuk ID/EN/campuran. Gunakan `[arm-small]` untuk Small, model bawaan API. Pisahkan hasil sepuluh klip panjang dan lima klip baru. Pengujian memakai pemetaan bahasa aplikasi dan audio sintetis, tanpa data pengguna.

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
4. Gunakan backend yang sama dan input operator privat. Periksa sisa kuota dan plan +1 tanpa perubahan lain. Setelah VM tersedia kirim IP melalui pemilik ke Luna untuk staging.recaps.id. DNS milik Luna. Verifikasi firewall, Docker, ARM native dan origin privat sebelum smoke publik yang disetujui.
5. Ulangi drill luar host dengan backup terjadwal, uji gangguan origin dan pemulihan, Grafana dan email, SMTP aplikasi, integrasi storage, penghapusan, evaluasi ARM dan biaya. Bukti sintetis Tencent di [observability](observability.md) tidak menutup pengujian staging. Jangan undang atau merge.
6. Jika akses operator lama tidak lagi dipercaya, cabut aksesnya dan rotasi deploy SSH, token extension, SMTP, kredensial storage, webhook Stripe, kunci LLM serta webhook monitoring yang pernah dibagikan. Kunci OCI yang ada dipertahankan untuk pekerjaan ini. Rotasi OCI hanya jika diperlukan dan disetujui. Invalidasi sesi terdampak dan periksa audit sumber.

Jangan commit file env/plan/state/backup, jangan memakai kredensial produksi untuk tes, jangan menurunkan migrasi atau memulihkan ke DB aktif otomatis, jangan memperluas kuota atau menerbitkan DNS sebelum persetujuan. Risiko terbesar saat ini ialah DoS parser/media dan penyimpanan, entitlement billing, serta biaya provider dan privasi. Rincian [keamanan](security.md).
