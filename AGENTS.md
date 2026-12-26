# Agen developer Recaps

## Awal dan akhir sesi

1. Jalankan [skill wajib serah terima Recaps](skills/recaps-agent-handover/SKILL.md) dan baca aturan direktori terkait. Cari catatan Mem0 terbaru dan topik tugas. Acuan tunggal progres beta adalah [checklist #43](https://github.com/mirzasnowy/recaps/blob/docs/review-community-candidate/docs/legacy/checklist.md). Baca `checklist.md`, `handover.md`, `blockers.md` dan `release.md` dari `docs/legacy` pada head #43. Gunakan GitHub atau `git show SHA:docs/legacy/NAMA.md` bila checkout berbeda.
2. Periksa `git status -sb`, `git branch --show-current`, `git log -1`, `gh pr view 21 --json state,isDraft,headRefName,headRefOid,mergeStateStatus` dan `gh pr checks 21`. Cek juga PR tugas dan pastikan SHA cocok. Jika Mem0 bertentangan dengan repo, Git atau CI terkini, ikuti bukti terkini dan perbaiki Mem0. Jika akses tidak tersedia, nyatakan batas verifikasinya.
3. Pecah pekerjaan besar menjadi PR satu tujuan yang dapat diuji, di-commit, ditinjau dan di-merge secara mandiri. Gunakan branch berumur jam atau hari. Matikan fitur belum siap melalui konfigurasi atau feature flag.
4. Perbarui keempat dokumen saat bukti berubah. Tulis Mem0 lengkap dengan [templat bersama](skills/recaps-agent-handover/mem0-template.md), lalu baca ulang. Saat limit tersisa 10%, hentikan fitur baru dan tuntaskan serah terima.

Jangan merge PR #21, upgrade PAYG, buka undangan beta atau aktifkan billing live. Hanya operator yang ditunjuk boleh mengubah DNS. Jangan commit rahasia, state, tfvars, plan, ekspor sesi, transkrip kredensial atau cadangan. Jangan menjalankan apply, destroy, deploy publik atau membuat resource berbayar tanpa izin khusus. E5 hanya baca-saja. Periksa efek otomatis merge termasuk CD dan penghapusan branch.

## Mem0 lokal bersama

Memori ini khusus developer. Tidak ada koneksi ke aplikasi Recaps. Agen 1–4 di laptop yang sama menjalankan perintah dari checkout tempat Mem0 dipasang. Gunakan folder instalasi yang sama saat berpindah worktree. Clone baru tidak membawa folder tersebut. Jika instalasi tidak ada, gunakan dokumen dan Git, laporkan kekosongan itu dan jangan beralih ke Mem0 hosted.

```powershell
$mem = 'data/agent-mem0/mem.py'
python -I -B $mem latest
python -I -B $mem search 'Apa yang menghambat pembangunan image Docker staging?' --limit 2
```

Mem0 OSS 2.2.1 memakai Qdrant lokal di `data/agent-mem0/store/`, koleksi `recaps_dev`, satu `user_id` yaitu `recaps-developers`. Akses bergantian lewat kunci berkas. Model multilingual E5 ONNX berjalan di CPU. Riwayat SQLite Mem0 hanya di RAM. Telemetri dan ekstraksi LLM dimatikan. Tidak perlu server, Docker, API key atau database eksternal. Data di disk berupa teks dan vektor lokal tanpa enkripsi aplikasi.

Tulis konteks terstruktur yang cukup untuk meneruskan pekerjaan dari bukti terakhir. Pecah catatan panjang sesuai batas peluncur dan tulis indeks terakhir. Periksa sendiri sebelum memasukkannya di baris perintah. Jangan masukkan alamat, informasi pribadi, isi rapat, log mentah, kredensial, kunci, state, tfvars, plan atau transkrip sesi, termasuk ke kueri. Filter lokal hanya pemeriksaan tambahan.

- `python -I -B $mem put TOPIK SHA 'bagian yang sudah ditinjau'` menambah atau mengganti satu topik. Gunakan slug pendek dan SHA aktual. Periksa `latest` sebelum mengganti agar hasil agen lain tidak tertimpa.
- `python -I -B $mem delete ID` menghapus satu catatan aktif. Cocokkan ID dengan hasil `latest` atau `search` dahulu. Baca ulang untuk memastikan. Salinan lama tidak berubah, sehingga koreksi perlu diperiksa lagi saat restore.
- `python -I -B $mem backup` membuat salinan di `data/agent-mem0/backups/` berisi store, model, peluncur dan versi paket. Perintah memeriksa SHA-256 dan mencoba pencarian dari salinan sementara. Ulangi dengan `python -I -B $mem verify NAMA_FOLDER_CADANGAN`. Cadangan pada disk yang sama tidak melindungi dari kehilangan laptop. Simpan salinan terverifikasi pada media privat terenkripsi yang disetujui.
- Untuk pemulihan, salin isi satu cadangan tepercaya ke direktori baru. Di sana buat `.venv` Python 3.12 dan pasang paket dari `requirements.txt`. Jalankan `latest` dan `search`, cocokkan ID, SHA dan isi dengan bukti terkini. Alihkan semua agen bersama setelah verifikasi. Jangan menimpa store aktif.
