# Runbook operator

## Alarm Tencent dan verifikasi IAM

Di VPS pendukung, jangan ubah relay. Unit di [ops](../../ops/) dijalankan systemd. Probe dan receiver berbagi direktori state privat. Pengirim menggunakan LoadCredential dari /etc/recaps-alarms, direktori root 0700, dua file root 0600. Kunci khusus dibuat di VPS. Hanya bagian publik didaftarkan. Jangan memasang profil operator atau menyalin kredensial ke image, log, tiket maupun repository.

```bash
sudo systemctl is-active recaps-probe.timer recaps-alert.timer recaps-inbox.service
sudo systemctl show recaps-alert.service -p Result -p ExecMainStatus
sudo stat -c '%a %U' /etc/recaps-alarms/{signer,config}
sudo cat /var/lib/recaps-probe/status.json
sudo tail -n 8 /var/lib/recaps-probe/publish.jsonl
sudo wc -l /var/lib/recaps-probe/{inbox,grafana,selftest}.jsonl
```

Setelah izin uji email, jadwalkan satu pasangan sintetis berikut dan tutup SSH. Cek audit melalui sesi baru setelah sedikitnya dua siklus. Bila cooldown berlaku tunggu lima menit. Jangan reset audit, menghapus offset atau memicu ulang saat masih mengantre.

```bash
sudo systemd-run --on-active=25s --timer-property=AccuracySec=1s -p DynamicUser=yes -p User=recaps-probe -p StateDirectory=recaps-probe -p StateDirectoryMode=0700 -p NoNewPrivileges=yes -p ProtectSystem=strict /usr/bin/python3 -I -B /opt/recaps-monitor/ons_alerts.py --selftest
```

Cocokkan setiap attempt dengan accepted/error dan pasangan judul TEST. HTTP 202 berarti OCI menerima permintaan. Pastikan penerima mengonfirmasi kedua email. Jika gagal periksa jam UTC, DNS keluar, policy dan fingerprint lewat operator. Jangan mencetak config atau bearer. Periksa [policy dan bukti](observability.md). Periksa ulang can-use-console-password=false melalui IAM user get dan Identity Domains sesudah perubahan. Jangan ikuti email aktivasi akun mesin. Konfirmasi subscription EMAIL adalah operasi terpisah.

Setelah IP staging ditetapkan dan DNS Luna cocok, isi RECAPS_ORIGIN_IP di /etc/recaps-probe.env privat, lalu jalankan recaps-probe.service. Pantau origin.json dan telemetry_stale. Sumber statistik dari Oracle belum dipasang. Jangan meletakkan status privat, inbox atau konfigurasi di web root. Siapkan tunnel Grafana terpisah sebelum menguji webhook nyata.

## Preview lokal

Gunakan dua terminal PowerShell dari root repo. Siapkan Python 3.11+, uv, Node.js 22 dan npm. Di checkout baru, jalankan baris instalasi sekali. Jika dependensi sudah tersedia, langsung jalankan server. Gunakan profil browser uji dan data sintetis. [Preview](../../apps/api/local_preview.py) mengikat API dan WebSocket ke loopback, menonaktifkan email keluar, Google, Stripe dan LLM eksternal. Gunakan alamat `127.0.0.1` di kedua terminal dan browser agar origin cocok.

**Terminal API**

```powershell
Set-Location apps/api
uv sync --frozen --extra dev
.\.venv\Scripts\python.exe local_preview.py
```

**Terminal web**

```powershell
Set-Location apps/web
npm.cmd ci
npm.cmd run dev -- --hostname 127.0.0.1 --port 3210
```

Di terminal ketiga jalankan pemeriksaan berikut. Hasil normal berturut-turut `ok` dan `True`. Jika gagal, periksa terminal API dan port 8000. Hentikan masing-masing server dengan Ctrl+C setelah latihan.

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/healthz).status
(Invoke-RestMethod http://127.0.0.1:8000/api/v1/auth/options).preview
```

### Audio sintetis dan Mode Privat

Di Windows PowerShell dengan suara bahasa Inggris terpasang, buat WAV uji di folder sementara. Simpan terminal ini untuk menjalankan tes.

```powershell
Add-Type -AssemblyName System.Speech
$sample = Join-Path $env:TEMP ("recaps-" + [guid]::NewGuid() + ".wav")
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice.SetOutputToWaveFile($sample)
    $voice.Speak('We have approved the budget. The proposal will be sent on Friday. Thank you for joining the meeting.')
} finally {
    $voice.Dispose()
}
Write-Output $sample
```

1. Tanpa akun, buka [Atur AI](http://127.0.0.1:3210/app/settings?tab=ai). Pilih **Whisper di perangkat** dan **Unduh model**. Tunggu **Siap digunakan offline**. Browser mengambil runtime dari web lokal dan model publik dari Hugging Face. Bila gagal, cek permintaan aset di Network, koneksi dan ruang penyimpanan.
2. Kembali ke [Mode Privat](http://127.0.0.1:3210/app/private), pilih **File** dan WAV tadi. Pilih **Inggris**. Setelah halaman siap, pilih **Offline** di DevTools → Network lalu **Transkripsi di perangkat**. Cari kata *proposal* dan *Friday*. Periksa bahwa tidak ada unggahan audio atau teks.
3. Di DevTools → Application → IndexedDB → `recaps-private` → `sessions`, periksa `audio` dan `segments`. Model ada di Cache Storage. Kembalikan Network ke **Online**, buka [Rapat saya](http://127.0.0.1:3210/app), lalu buka catatan tadi di profil dan origin yang sama.
4. Jelaskan kapan data keluar. Teks langsung melalui layanan pengenalan suara browser dapat mengirim suara. Setelah konfirmasi, penyedia transkripsi menerima audio, peringkas menerima transkrip, dan tanya jawab menerima pertanyaan serta kutipan. Salinan cloud perlu dipilih dan dikonfirmasi terpisah. Lihat [pilihan AI dan penyimpanan](../rancangan-akses-dan-ai.md).

### Unggah di Cloud lokal

[Daftarkan akun uji lokal](http://127.0.0.1:3210/register) dengan alamat unik di `example.com` dan kata sandi khusus latihan. Buka [Unggah ke cloud](http://127.0.0.1:3210/app/new), pilih WAV yang sama, bahasa Inggris dan **Unggah dan proses**. Ikuti [jejak unggahan](architecture.md#jejak-unggahan-cloud) di Network sampai **Buka rapat** muncul. Preview menyimpan SQLite dan file di `apps/api/data/preview/`.

Tanpa model server, preview memakai FakeASR. Untuk menguji ucapan sungguhan di jalur Cloud lokal, siapkan FFmpeg dan FFprobe pada PATH, gunakan `uv sync --frozen --extra dev --extra ml` di `apps/api`, sediakan model faster-whisper lengkap di `apps/api/models/whisper-base/` termasuk `model.bin`, lalu mulai ulang API. Whisper Tiny di browser bekerja terpisah.

### Latihan Referensi

Di [Referensi](http://127.0.0.1:3210/app/kb), bandingkan TXT pendek dan TXT berisi 500.001 huruf. Yang pertama harus diindeks. Yang kedua harus berstatus **Gagal** dengan petunjuk membagi file. HTTP 202 pada konfirmasi hanya menandakan penerimaan. Periksa status akhir di daftar dokumen. [B01](blockers.md) menjelaskan batas parser lain.

Dari root repo, dengan kedua server aktif dan Edge terpasang, jalankan regresi. Tes browser membuat TXT sendiri.

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m pytest -q tests/test_document_limits.py
Set-Location ../web
$env:BROWSER_CHANNEL = 'msedge'
npm.cmd run test:preview -- --grep "document over the text limit"
```

Untuk menjalankan seluruh preview dengan kedua model, lanjutkan di terminal yang menyimpan `$sample`, dari `apps/web`. Tes memakai mikrofon simulasi dan mengunduh model publik ke profil browser uji.

```powershell
$env:RECAPS_SAMPLE_WAV = $sample
$env:CHECK_LOCAL_WHISPER = '1'
npm.cmd run test:preview
```

## QA terisolasi di Linux

Jalankan di Linux dari direktori rilis yang disetujui. Contoh berikut untuk **QA Stack** saja. Docker, OCI, objek backup dan server harus berada di akun/namespace yang benar.

```bash
docker compose -p recaps-qa -f eval/load/compose.qa.yml up -d --wait
docker compose -p recaps-qa -f eval/load/compose.qa.yml exec -T api /tmp/qa/bin/python /probe.py
docker compose -p recaps-qa -f eval/load/compose.qa.yml ps
docker compose -p recaps-qa -f eval/load/compose.qa.yml stop
```

Output sehat: API dan PostgreSQL healthy, Redis running, probe menghasilkan HTTP 2xx dan p95 per jumlah pengguna. Fixture QA memakai FakeASR.

## Staging dan produksi

Untuk E5 privat, gunakan [overlay privat](../../docker-compose.private.yml) bersama Compose ≥ 2.24.4.
Tetapkan `RECAPS_MODEL_ROOT` ke induk kedua direktori model di host. UID 10001 harus dapat
membaca isi `e5` dan `whisper-small`. Direktori induk tetap privat. Periksa konfigurasi
efektif tanpa mencetak nilai env atau menjalankan kontainer.

```bash
docker compose -f docker-compose.yml -f docker-compose.private.yml config --format json |
  python3 scripts/check-origin.py --private
```

Overlay ini tidak menerbitkan port host. Pertahankan kedua opsi `-f` untuk setiap perintah
staging privat. Jangan gabungkan dengan overlay small. Konfigurasi ini memerlukan image
yang mendukung `REGISTRATION_ENABLED`. Buktikan penolakan akun baru sebelum mengizinkan akses.

Staging Oracle masih perlu artefak ARM64, DNS staging yang disetujui, env privat terpisah, bucket dan DB uji. Pakai `COMPOSE_PROJECT_NAME=recaps-staging` dan direktori terpisah. Jalur publik masih ditahan.

Untuk dua proyek Compose di host yang sama, jalankan `python3 -B scripts/check-environment-isolation.py --production NAMA_PROYEK_PRODUKSI --staging NAMA_PROYEK_STAGING` lewat jalur operator baca saja. Skrip memeriksa jaringan dan volume, konsistensi konfigurasi layanan, nama bucket serta penggunaan ulang kredensial. Keluaran hanya berisi status pemeriksaan. Host berbeda atau basis data eksternal memerlukan bukti identitas dan cakupan izin secara privat.

Setelah konfigurasi dipastikan terpisah, gunakan akun sintetis khusus per lingkungan. Pastikan sesi sendiri diterima dan sesi dari lingkungan lain ditolak di kedua arah. Periksa izin bucket dengan objek sintetis, termasuk penolakan saat objek diakses identitas lingkungan lain. Laporan hanya memuat hasil uji tanpa cookie, URL bertanda tangan, DSN atau secret.

Di staging yang sudah memiliki rilis dan file env tervalidasi, urutan operasi:

```bash
export COMPOSE_PROJECT_NAME=recaps-staging
export TAG="sha-${RELEASE_SHA:?set full approved commit SHA}"
docker compose config -q
docker compose pull
docker compose --profile backup run --rm --no-deps backup
# Pastikan sebelumnya DB dan Redis sehat. Hentikan di sini sampai bukti backup
# terenkripsi di luar host dan hasil restore drill kandidat diperiksa.
test "${VERIFIED_BACKUP_SHA:-}" = "$RELEASE_SHA" || exit 1
docker compose run --rm --no-deps migrate
docker compose up -d --wait --no-deps api stream worker web caddy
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

Produksi memakai SHA yang sama dengan staging lulus, backup sebelum migrasi yang sudah bisa dipulihkan, job GitHub Environment production setelah persetujuan. CD tidak melakukan SSH. Biarkan `RECAPS_PUBLISH_IMAGES` nonaktif sampai ada izin publikasi. Gunakan SHA lengkap dan jangan menjalankan contoh migrasi sebelum memverifikasi backup untuk SHA tersebut. Selesaikan B07 sebelum memakai CD untuk Oracle. Rollback ke tag sebelumnya hanya jika skema kompatibel: set `TAG`, `docker compose pull`, `docker compose up -d --wait --no-deps api stream worker web caddy`, ulang smoke tanpa menjalankan ulang migrasi. Jika tidak kompatibel, hentikan penulisan, ambil snapshot kondisi rusak dan jalankan dari salinan restore terpisah setelah persetujuan.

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

### Cadangan terenkripsi di dua tujuan

Unit `recaps-offsite-backup.timer` menjalankan `scripts/backup-offsite.sh` setiap pukul 02.30 WIB. Siapkan `age` dan `rclone` pada host. Buat konfigurasi root dengan mode 0600 di `/etc/recaps/backup-offsite.env` yang memuat `COMPOSE_FILE` sesuai deployment serta `RECAPS_BACKUP_OCI` dan `RECAPS_BACKUP_TENCENT` dalam bentuk `remote:bucket/prefix`. Gunakan dua konfigurasi remote yang mengarah ke layanan berbeda. Simpan konfigurasi rclone dan daftar penerima age di jalur `LoadCredential` unit. Simpan identitas privat pemulihan di luar host.

Dump PostgreSQL dikirim langsung ke age. Skrip mengunggah ciphertext, membaca ulang isinya di kedua tujuan, dan mencocokkan SHA-256. File `/var/lib/recaps-backup/last-success` hanya diperbarui setelah kedua ciphertext dan checksum terverifikasi. Alert jika file tidak ada, usianya melebihi target, atau unit gagal. Skrip tidak menghapus salinan remote. Terapkan retensi bucket sesuai persetujuan operator.

Jika profil di origin hanya boleh upload dan list, set `RECAPS_BACKUP_MODE=upload-only` dan `RECAPS_BACKUP_MAX_BYTES` ke batas ciphertext per tujuan. Misalnya 1 MiB untuk satu database QA kecil. Skrip membatasi percobaan dan mencatat `last-upload` setelah kedua objek dan checksum diterima. Usia berkas ini hanya mengukur pengiriman. Untuk bukti kesehatan backup, pengawas perlu memverifikasi salinan di kedua tujuan lewat profil baca terpisah. Konfirmasi profil origin gagal membaca isi objek, menulis ke luar tujuan uji dan menghapus objek fixture. Gunakan konfigurasi backend yang mendukung upload dengan izin itu. Batas byte hanya membatasi arsip, sementara biaya VM, percobaan API, retensi dan transfer harus dinilai terpisah.

Untuk satu latihan terjadwal, gunakan proyek Compose PostgreSQL QA terpisah dan timer systemd sekali jalan dengan batas waktu unit. Simpan lingkungan, penerima age dan konfigurasi rclone uji di direktori privat yang terpisah dari konfigurasi produksi. Catat waktu timer, waktu snapshot, status keluar unit, dan ukuran arsip. Pertahankan timer berulang dalam keadaan nonaktif sampai hasil dua pemulihan dikonfirmasi.

Jalankan unit sekali dan verifikasi kedua tujuan serta pemulihan sebelum mengaktifkan timer berulang. Di host pemulihan yang terpisah, siapkan PostgreSQL dan ekstensi yang sesuai dengan sumber. Buat dua database kosong dengan nama berawalan `recaps_restore_` dan pemilik peran pemulihan. Tetapkan `PGHOST` dan `PGUSER` khusus server itu. Set `RECAPS_RESTORE_RCLONE_CONFIG` ke profil rclone baca-saja dan `RECAPS_RESTORE_AGE_IDENTITY` ke jalur identitas pemulihan di luar origin. Gunakan `TMPDIR` privat pada media terenkripsi atau tmpfs yang cukup untuk ciphertext dan dump. Ambil nama arsip dari `last-success` untuk mode verified atau dari `last-upload` untuk diperiksa secara mandiri.

Set `RECAPS_RESTORE_EXPECTED_SHA256` dari receipt yang diambil melalui jalur tepercaya di luar storage, misalnya SSH operator yang sudah diverifikasi. Nilainya harus sama saat memulihkan dari kedua tujuan.

```bash
bash scripts/restore-offsite.sh "$OCI_BACKUP_REMOTE" "$ARCHIVE" recaps_restore_oci
bash scripts/restore-offsite.sh "$TENCENT_BACKUP_REMOTE" "$ARCHIVE" recaps_restore_tencent
```

Skrip memverifikasi checksum ciphertext dan dekripsi sebelum menulis ke DB. `pg_restore` memakai satu transaksi, dengan pemilik dan hak dari lingkungan pemulihan. Gunakan `verify-migration.py` untuk mencocokkan versi skema, relasi pemilik dan isi dengan snapshot acuan. Uji layanan sebelum mencatat RTO dari mulai pemulihan sampai smoke lulus. Catat waktu pemulihan DB per tujuan dan titik data terakhir yang kembali saat mengukur RPO. Uji usia hasil penjadwalan, termasuk kegagalan satu siklus. Jalur ini mencadangkan PostgreSQL. Ikuti kebijakan retensi audio dan pulihkan objek yang dipertahankan secara terpisah.

| Insiden | Tindakan |
|---|---|
| Oracle down | Tencent kirim alert/status, cek console dan disk, pulihkan VM/DB dari salinan luar host sesuai persetujuan. |
| Tencent down | Oracle tetap origin, hentikan penjadwalan salinan kedua yang gagal dan sediakan monitor eksternal sementara. |
| Redis mati | Tahan live/queue, cek disk/memori/AOF, pulihkan lalu rekonsiliasi job dan lease. |
| Postgres atau disk penuh | Batasi kerja tulis dan upload, cek log/volume/temp, ekspor data prioritas, perluas hanya setelah cek kuota dan izin. Jangan hapus volume. |
| ASR macet | Cek worker heartbeat, umur job dan log kode error; tutup admission, restart service yang macet, kompensasi kuota idempotent. |
| LLM gagal | Cek provider dan anggaran, nonaktifkan jalur berbayar bila perlu dan tampilkan status yang tepat. |
