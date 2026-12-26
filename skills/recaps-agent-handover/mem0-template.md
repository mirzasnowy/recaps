# Mem0 per batch

Satu serah terima terdiri dari lima catatan yang dibaca bersama. Pilih awalan unik, misalnya `beta43a`. Periksa `latest` agar catatan orang lain terjaga. Tulis empat bagian, lalu indeks terakhir dengan SHA head terverifikasi yang sama. Isi setiap bidang dengan bukti atau alasan spesifik mengapa belum tersedia. Tambah bagian bernomor dan rujuk dari indeks bila perlu.

Peluncur lokal membatasi slug sampai 23 karakter, isi sampai 760 karakter satu baris dan embedding sampai 512 token. Pisahkan bidang dengan ` | `. Gunakan SHA pendek di isi dan nama branch lengkap di GitHub melalui nomor PR. Gunakan alias host dan nomor issue sebagai pengganti URL, IP dan data sensitif. Tinjau secara manual. Hindari PII, isi rapat, audio, kunci, log mentah, data akses, state, plan dan berkas konfigurasi privat. Jangan melemahkan filter.

## Urutan penulisan

| Akhiran | Bidang yang wajib terisi |
| --- | --- |
| `-git` | **official_status** hitungan checklist sebelum dan sesudah pada SHA yang sama dengan bukti, PR, branch, basis, head, CI, status merge dan issue. **github_green** kontribusi aktual hari ini, commit main, PR, review, issue yang dibuka atau ditutup dan alasan tertahan. |
| `-draft` | **local_draft** hitungan dan perbedaan per worktree, index atau berkas belum terkirim, pemetaan ke bukti GitHub, duplikasi dan alasan menahan setiap draf. **decisions** arahan pemilik, keputusan agen, alasan serta fitur yang tetap mati. |
| `-uji` | **staging_e2e** host, layanan hidup, alur, hasil, kondisi berhenti. **evidence** SHA pengujian, lingkungan, CI, layanan nyata, perangkat, inbox, restore dan data manusia. Untuk ASR catat dataset, jumlah, bahasa, model, mode, target, WER awal dan akhir, RTF dan RAM. Untuk RAG atau koreksi catat kutipan, kesalahan dan independensi penilai. **limits** apa yang belum terbukti. |
| `-izin` | **blockers** butir terbuka, dampak, pemilik dan bukti penutup. **permissions** batas yang diberikan, dilarang dan ditunggu. **risks** biaya aktual dan kredit, bentuk VM, PAYG, data, keamanan, vendor, privasi, rollback, tanggal migrasi dan hapus. |
| `-index` | **topic**, **time_wib**, **mission**, daftar bagian dan catatan yang digantikan. **next_batch** satu tujuan, branch atau PR, batas file dan bukti selesai. **handover_prompt** instruksi langsung untuk agen berikutnya. Catat nomor kluster yang berubah dan belum disentuh. |

Gunakan nomor kluster tetap. 1 produk, 2 UX, 3 frontend/PWA/extension, 4 API, 5 data/queue, 6 AI/evaluasi, 7 infra, 8 observability/support, 9 keamanan/privasi, 10 billing/kuota, 11 analytics, 12 QA, 13 dokumentasi, 14 workflow, 15 pilot/growth, 16 risiko/biaya/vendor.

Jalankan dari checkout pemilik instalasi Mem0. Ganti variabel dengan nilai yang sudah diperiksa. Ulangi `put` untuk setiap bagian. Jika gagal, selesaikan bagian yang kurang sebelum menerbitkan indeks.

```powershell
$mem = 'data/agent-mem0/mem.py'
python -I -B $mem latest --limit 10
python -I -B $mem put $topik $sha $isi
python -I -B $mem latest --limit 10
```

Baca ulang isi, SHA dan topik setiap bagian. Naikkan batas bila agen lain menulis bersamaan. Cocokkan lagi dengan GitHub jika head bergerak.
