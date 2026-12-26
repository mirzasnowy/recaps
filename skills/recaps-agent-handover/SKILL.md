---
name: recaps-agent-handover
description: Wajib saat memulai, menyinkronkan atau menyerahkan pekerjaan Recaps. Cocokkan PR, CI, checklist dan bukti staging closed beta dengan Git serta Mem0 lokal.
---

# Serah terima Recaps

Tujuannya satu alur closed beta yang terbukti di staging. Naikkan checklist GitHub lewat bukti dan kontribusi nyata. Gunakan bahasa Indonesia dengan pemilik, bahasa Inggris untuk commit, PR, review dan issue.

## Mulai sebelum mengedit

1. Baca [AGENTS.md](../../AGENTS.md), aturan direktori dan Mem0 `latest` berikut semua bagian indeks terbaru. Cari topik tugas. Jika usang, koreksi dari GitHub, Git, CI dan bukti staging sebelum coding.
2. Baca `docs/legacy/{checklist,handover,blockers,release}.md` pada SHA target. Periksa `git worktree list`, status setiap worktree, head remote, PR #21, PR tugas dan issue terkait. Pertahankan index dan draf agen lain.
3. Dari checkout yang diperiksa jalankan `python -I -B skills/recaps-agent-handover/sync-check.py --pr 43` dengan nomor PR aktual, atau `--branch NAMA`. Gunakan jalur absolut ke skrip bila skill ada di worktree lain. Skrip membaca API publik tanpa login dan Mem0 dari checkout utama. Kode 0 untuk kecocokan teknis, 1 untuk selisih atau syarat belum terpenuhi, 2 untuk kegagalan pemeriksaan. Periksa juga `gh pr checks NOMOR` bila tersedia. Jika akses terbatas, catat tepat apa yang belum terverifikasi.
4. Laporkan kembali misi, branch, SHA basis dan head, hitungan GitHub, draf, blocker, izin, batas file, risiko, bukti selesai dan langkah berikutnya.

## Satu batch

- Ambil satu blocker yang mendekatkan staging. Gunakan satu branch singkat dan satu PR atau issue terkait. Uji alur nyata, catat lingkungan, kegagalan dan batas. Bedakan CI, lokal, simulasi, audio manusia, staging, perangkat fisik, inbox dan restore.
- Commit terlingkup, push segera, periksa CI pada SHA itu. Perbaiki kegagalan. Merge hanya bila kecil, ditinjau, memuat basis terkini, CI lulus dan semua efek diizinkan. Cek CD dan penghapusan otomatis. Jaga #21 dan turunannya dari merge pintas.
- Cocokkan checklist di head PR dengan bukti. Jangan jumlahkan cabang, pecah butir demi angka, buat branch laporan, atau ulangi tes tanpa perubahan yang relevan. Hentikan klaim progres bila SHA, PR, CI, checklist, bukti staging atau verifikasi Mem0 belum jelas.

## Izin dan akhir sesi

E5 hanya baca-saja. Tanpa izin khusus dilarang merge #21, ubah DNS atau infrastruktur, deploy, VM kedua, SSH global, kredensial baru, PAYG, billing live, undangan, pendaftaran publik, penghapusan data, branch, state, cadangan atau worktree. Tahan vendor baru, analytics eksternal, ASR eksternal default, publikasi dan pesan eksternal di luar kerja GitHub yang disetujui. Minta satu izin spesifik saat benar-benar terhalang.

Saat sisa limit 10%, hentikan fitur baru. Tuntaskan commit, push, PR atau issue, cek CI, perbarui empat dokumen bila status berubah dan [Mem0 lengkap](mem0-template.md). Baca ulang semua bagian. Laporkan staging dahulu, checklist resmi, SHA, CI, merge, batas, draf, kluster yang bergerak dan tersisa, blocker dan satu tujuan penerus.
