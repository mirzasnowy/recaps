# Keamanan dan respons insiden

Batas kepercayaan: browser anonim, akun dengan sesi ber-cookie, token extension, jaringan Compose internal, worker yang membuka file tidak tepercaya, object storage privat, provider AI/Stripe/SMTP dan CI. Jangan perlakukan hasil parsing, teks dokumen, header klien atau event billing sebagai otorisasi.

[Blocker B01–B13](blockers.md) merinci ancaman dan tes. Periksa parser/ffmpeg DoS, storage fill, body besar, webhook palsu, token bocor, rate limit di belakang Caddy, Redis exposure, cache SW, salah upload Privat dan kutipan RAG palsu. Cek owner pada tiap query, batas sumber daya sebelum model/parse dan provenance pada setiap panggilan eksternal. [Tes isolasi](../../apps/api/tests/test_isolation.py) dan [tes produksi](../../apps/api/tests/test_production.py) menjadi dasar awal.

**Sebelum merge** tinjau diff dan migrasi, lulus CI/CodeQL pada SHA terbaru, tes regresi untuk modul diubah dan lint dokumen. **Sebelum publik** lakukan uji silang akun di staging, jalur penghapusan, consent, SMTP, pengunggahan langsung bucket, TLS dan restore. Buktikan alert eksternal dan batas biaya. Verifikasi NAS/DB/Redis hanya internal serta Cloudflare tidak menyimpan API privat/sesi. Billing dan OAuth bisa tetap off jika belum diuji.

**Token bocor** cabut di Pengaturan atau DELETE `/api/v1/api-tokens/<id>` dengan sesi pemilik, cek permintaan berikutnya ditolak. Jika scope atau data terdampak, catat waktu dan jumlah objek tanpa isinya. Hentikan jalur berisiko, cabut rahasia di penyedia, pasang nilai baru di environment produksi, restart proses terkait, uji penolakan nilai lama, cek audit dan perbarui handover. Untuk Stripe, LLM, storage, SMTP dan SSH gunakan kredensial terpisah dan hak minimum. Jangan mengganti kunci OCI pengguna tanpa persetujuan.

Jangan menaruh audio, transkrip, isi dokumen, prompt, email pengguna, body, cookie, token, URL bertanda tangan, file env, Terraform state/plan, backup atau private key di log, Git, tiket atau dokumen. Gunakan kategori error, waktu, versi rilis, metrik agregat dan request ID yang dibuat server.
