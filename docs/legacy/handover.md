# Serah terima

## Posisi branch dan bukti

Branch `feat/community-screens`, [PR #21](https://github.com/mirzasnowy/recaps/pull/21) menuju `main`. Tujuh pemeriksaan lulus pada `f4d702a`. Untuk setiap revisi jalankan `gh pr view 21 --json state,headRefOid,mergeable` dan `gh pr checks 21`. Hasil lama hanya berlaku untuk SHA yang diuji.

**Titik lanjut di laptop.** Sesi sebelumnya terputus saat menulis B03. Batas body, SSE, ekspor, webhook, token extension, lease Redis dan cache PWA sudah memiliki perubahan terpisah. Lihat [status per kontrol](blockers.md) dan [syarat rilis](release.md). Sertakan migrasi 0004, 0005 dan 0006 sebelum uji staging. Dokumen lama yang sedang diterjemahkan, catatan sesi, gambar dan draft monitoring di `ops/` serta `app/ops.py` perlu ditinjau terpisah.

Untuk latihan pertama, jalankan [preview lokal](runbook.md#preview-lokal) lalu ikuti [unggahan Cloud](architecture.md#jejak-unggahan-cloud). Tes [Referensi](../../apps/web/tests/preview.spec.mjs) mencakup dokumen melampaui batas. Sebelumnya halaman menampilkan `document_limits` dan pesan sedang diindeks bersamaan. Perbaikan `7a0f35f` mengikuti status daftar dokumen dan menjelaskan cara membagi file.

| Permukaan | Uji terakhir yang diketahui |
|---|---|
| API | Di `apps/api`, `.\.venv\Scripts\ruff.exe check . --no-cache` dan `.\.venv\Scripts\python.exe -B -m pytest -o addopts= -q -p no:cacheprovider` lulus. Baseline awal 84 tes lokal termasuk 3 tes B03, menggunakan SQLite dan FakeASR. Ada peringatan deprekasi TestClient/httpx. |
| Web | Di `apps/web`, `npm.cmd run typecheck` dan `npm.cmd run lint` lulus. Edge lulus 11 tes preview dengan WAV sintetis termasuk unggah, WebSocket, dan batas dokumen. Tes Whisper offline terpisah lulus untuk file dan rekaman WebM. Unduhan model sempat timeout dan satu permintaan sesi terputus sebelum pengujian ulang berhasil. Lihat [perintah dan prasyarat](runbook.md#latihan-referensi). |
| Tencent | 168 respons sukses pada QA internal, 4 pengguna simulasi p95 27,6 ms (43,1 request/detik). FakeASR, belum ada pengukuran transkripsi, trafik publik atau kapasitas Oracle. Restore PostgreSQL sintetis memulihkan empat akun, empat rapat dan 12 segmen beserta kepemilikan dan teks. Satu run gagal karena CRLF, lalu berhasil dengan LF. Tes Postgres mengizinkan tepat 2 dari 12 reservasi biaya bersamaan pada batas dua permintaan. |
| Workflow | [CI](../../.github/workflows/ci.yml) membangun web/API/extension, menjalankan migrasi serta drill restore di Postgres dan Playwright. [CodeQL](../../.github/workflows/codeql.yml) analisis statis, bukan audit menyeluruh. [CD](../../.github/workflows/cd.yml) memakai GHCR dan SSH, masih terikat overlay Tencent dan belum aman untuk tujuan Oracle. |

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
sebelum cleanup manual. Lanjutkan B03–B13, termasuk sisa B02 sebagaimana dicatat
di [blockers](blockers.md). Inventaris dan plan OCI belum dijalankan.

1. Tencent Jakarta 2 vCPU/2 GB sudah menjalankan Caddy dan NATS relay. Perlakukan port 80/443 sebagai milik relay. Inventaris bersihkan hanya stack QA terisolasi bila masih aktif dan disetujui. Jangan menyentuh proyek Compose relay.
2. Akun OCI dan login CLI dilaporkan bekerja. Home region yang direncanakan `ap-singapore-1`. Belum ada bukti inventaris VM/VCN/bucket/workspace Recaps atau tanggal trial yang persis. Domain dimiliki hingga 25 Desember 2027 menurut pemilik.
3. Kerjakan [blocker](blockers.md) sesuai urutan B01–B13. Jalankan regresi dan perbarui status setelah bukti. Rilis berbayar serta cloud publik tetap tertutup.
4. Lakukan inventaris/plan OCI baca-saja sesuai [panduan](oracle-terraform.md), minta persetujuan sebelum apply. Pada Oracle, verifikasi ARM64 lalu lakukan deployment privat dan smoke lengkap.
5. Ukur ASR dan RAG, latihan restore dari salinan luar VM, verifikasi alert dari Tencent dan integrasi (SMTP, object storage, billing jika diaktifkan). Ajukan closed beta dan DNS setelah bukti.
6. Jika akses operator lama tidak lagi dipercaya, cabut aksesnya dan rotasi deploy SSH, token extension, SMTP, kredensial storage, webhook Stripe, kunci LLM serta webhook monitoring yang pernah dibagikan. Kunci OCI yang ada dipertahankan untuk pekerjaan ini. Rotasi OCI hanya jika diperlukan dan disetujui. Invalidasi sesi terdampak dan periksa audit sumber.

Jangan commit file env/plan/state/backup, jangan memakai kredensial produksi untuk tes, jangan menurunkan migrasi atau memulihkan ke DB aktif otomatis, jangan memperluas kuota atau menerbitkan DNS sebelum persetujuan. Risiko terbesar saat ini ialah DoS parser/media dan penyimpanan, entitlement billing, serta biaya provider dan privasi. Rincian [keamanan](security.md).
