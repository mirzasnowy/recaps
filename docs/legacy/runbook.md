# Runbook operator

Jalankan di Linux dari direktori rilis yang disetujui. Contoh berikut untuk **QA Stack** saja. Docker, OCI, objek backup dan server harus berada di akun/namespace yang benar.

```bash
docker compose -p recaps-qa -f eval/load/compose.qa.yml up -d --wait
docker compose -p recaps-qa -f eval/load/compose.qa.yml exec -T api /tmp/qa/bin/python /probe.py
docker compose -p recaps-qa -f eval/load/compose.qa.yml ps
docker compose -p recaps-qa -f eval/load/compose.qa.yml stop
```

Output sehat: API dan PostgreSQL healthy, Redis running, probe menghasilkan HTTP 2xx dan p95 per jumlah pengguna. Fixture QA memakai FakeASR.

## Staging dan produksi

Staging Oracle masih perlu artefak ARM64, DNS staging yang disetujui, env privat terpisah, bucket dan DB uji. Pakai `COMPOSE_PROJECT_NAME=recaps-staging` dan direktori terpisah. Jalur publik masih ditahan. Di staging yang sudah memiliki rilis dan file env tervalidasi, urutan operasi:

```bash
export COMPOSE_PROJECT_NAME=recaps-staging
export TAG=sha-<commit-pendek>
docker compose config -q
docker compose pull
docker compose --profile backup run --rm --no-deps backup
docker compose run --rm migrate
docker compose up -d --wait
docker compose ps
docker compose logs --since 15m --tail 200 api stream worker
docker compose exec -T stream curl -fsS http://localhost:8001/healthz
docker compose exec -T postgres pg_isready -U recaps
docker compose exec -T api python -m app.ops
df -h /
free -m
curl -fsS https://<host-staging>/readyz
openssl s_client -connect <host-staging>:443 -servername <host-staging> </dev/null 2>/dev/null | openssl x509 -noout -dates
```

Ganti placeholder sebelum menjalankan. `app.ops` hanya tersedia jika draft monitoring ikut dirilis. Output normal: JSON status ok, Postgres menerima koneksi, worker aktif, antrean terkendali, sertifikat masih berlaku. `docker compose stop`, `docker compose start` dan `docker compose restart api stream worker` mengontrol service dalam project aktif. Hindari `down -v`. Overlay Tencent mengganti port origin dengan loopback 19081. Oracle tidak memakai overlay itu.

Produksi memakai SHA yang sama dengan staging lulus, backup sebelum migrasi yang sudah bisa dipulihkan, job GitHub Environment production setelah persetujuan. CD saat ini masih mengasumsikan overlay Tencent serta file remote sudah terpasang. Selesaikan B07 sebelum memakai CD untuk Oracle. Rollback ke tag sebelumnya hanya jika skema kompatibel: set `TAG`, `docker compose pull`, `docker compose up -d --wait`, ulang smoke. Jika tidak kompatibel, hentikan penulisan, ambil snapshot kondisi rusak dan jalankan dari salinan restore terpisah setelah persetujuan.

## Backup dan pemulihan

Jadwalkan [cleanup unggahan](../../ops/recaps-uploads.timer) sebelum membuka
unggahan cloud. Pada host staging yang sudah disetujui, sesuaikan nama proyek dan
`COMPOSE_FILE` dalam `/etc/recaps/cleanup.env` dan WorkingDirectory unit, kemudian
pasang kedua unit dari `ops/` ke `/etc/systemd/system/`. Setelah
`systemctl daemon-reload`, jalankan `systemctl enable --now recaps-uploads.timer`
dan verifikasi `systemctl list-timers recaps-uploads.timer` serta
`journalctl -u recaps-uploads.service -n 30`. Log sehat berisi
`uploads_cleanup_done`. Set CORS bucket agar origin staging boleh mengirim
`Content-Type` dan `If-None-Match`. Uji PUT pertama sukses, PUT kedua ke objek
yang sama ditolak dan PUT dengan panjang berbeda ditolak. Minta persetujuan
sebelum perubahan bucket produksi atau DNS.

`docker compose --profile backup run --rm --no-deps backup` menghasilkan dump di `./backups`, validasi katalog sebelum retensi. Draft timer `ops/recaps-backup.timer` ada di workspace dan belum menjadi bagian rilis. Pasang penjadwalan hanya setelah unit cocok dengan project dan direktori deployment. Salin dump terenkripsi ke bucket privat dan salinan kedua ke Tencent melalui kredensial sempit. Gunakan checksum dan uji dekripsi. Konfirmasi keberhasilan file terbaru di luar host. `bash scripts/restore.sh /path/to/verified.dump recaps_restore_test` memulihkan ke database terpisah. Periksa versi Alembic, jumlah, kepemilikan, isi dan smoke. Untuk data object storage yang memang dipertahankan, pulihkan ke prefix/bucket terisolasi dan verifikasi GET, metadata, checksum dan pemilik sebelum menghubungkan aplikasi. Audio kedaluwarsa tunduk [ADR](../adr/005-audio-tidak-dibackup.md).

| Insiden | Tindakan |
|---|---|
| Oracle down | Tencent kirim alert/status, cek console dan disk, pulihkan VM/DB dari salinan luar host sesuai persetujuan. |
| Tencent down | Oracle tetap origin, hentikan penjadwalan salinan kedua yang gagal dan sediakan monitor eksternal sementara. |
| Redis mati | Tahan live/queue, cek disk/memori/AOF, pulihkan lalu rekonsiliasi job dan lease. |
| Postgres atau disk penuh | Batasi kerja tulis dan upload, cek log/volume/temp, ekspor data prioritas, perluas hanya setelah cek kuota dan izin. Jangan hapus volume. |
| ASR macet | Cek worker heartbeat, umur job dan log kode error; tutup admission, restart service yang macet, kompensasi kuota idempotent. |
| LLM gagal | Cek provider dan anggaran, nonaktifkan jalur berbayar bila perlu dan tampilkan status yang tepat. |
