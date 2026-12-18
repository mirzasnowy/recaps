# Runbook Operasi Recaps

Perintah diasumsikan dijalankan di VPS di direktori deploy
(mis. `/opt/recaps`) kecuali disebut lain. Jangan pernah menempel isi
transkrip/audio/token ke log, tiket, atau chat saat menangani insiden.

## Cek status semua layanan

```bash
docker compose ps
curl -fsS https://$RECAPS_DOMAIN/healthz        # {"status":"ok"}
curl -fsS https://$RECAPS_DOMAIN/api/v1/healthz # bila healthz di bawah /api
docker compose exec -T postgres pg_isready -U recaps
docker compose exec -T redis redis-cli ping
df -h / && free -m && uptime
```

`/readyz` gagal > 2 menit = notifikasi segera (brief 14.4).

## Lihat log layanan tertentu

```bash
docker compose logs -f --tail=200 api
docker compose logs -f --tail=200 stream
docker compose logs -f --tail=200 worker
docker compose logs -f --tail=200 caddy
# Cari per request_id (log JSON terstruktur):
docker compose logs api | grep '<request_id>'
```

Log tidak boleh memuat isi transkrip/pertanyaan/jawaban/token. Bila
menemukan kebocoran seperti itu, perlakukan sebagai insiden keamanan.

## Restart satu layanan

```bash
docker compose restart api        # atau stream / worker / web / caddy
docker compose up -d --force-recreate worker
docker compose ps
```

Restart worker di tengah job aman: job idempotent dan di-retry RQ.
Restart stream memutus sesi live yang berjalan; klien menyambung ulang
dengan tiket baru (brief 10.6).

## Rollback rilis

```bash
# Lihat tag yang pernah terbit: GHCR package recaps-api / recaps-web,
# atau riwayat run CD di GitHub Actions.
TAG=<tag-sebelumnya> docker compose pull
TAG=<tag-sebelumnya> docker compose up -d
curl -fsS https://$RECAPS_DOMAIN/healthz
./scripts/smoke.sh   # BASE=https://$RECAPS_DOMAIN
```

Migrasi **tidak** di-rollback otomatis. Aturan migrasi aman (tambah →
ganti kode → hapus dalam rilis terpisah) membuat image lama tetap
cocok dengan skema baru; bila migrasi merusak, restore dari backup
(bagian di bawah) dan tulis post-mortem.

## Restore database

```bash
ls -lt /backups/recaps-*.dump | head
./scripts/restore.sh /backups/recaps-<stamp>.dump            # ke DB recaps
./scripts/restore.sh /backups/recaps-<stamp>.dump recaps_restore_test  # latihan
```

Latihan restore bulanan wajib: pulihkan dump terbaru ke DB kosong,
cek jumlah baris + satu transkrip terbaca, catat tanggal & durasi di
tabel bawah. Backup yang belum pernah diuji restore belum bisa
disebut backup.

| Tanggal | Dump | Tujuan | Durasi | Hasil | Oleh |
| --- | --- | --- | --- | --- | --- |
| _belum pernah_ | | | | | |

Backup harian: cron `scripts/backup.sh` (pg_dump -Fc, rclone opsional
terenkripsi, retensi lokal 14 hari). Alert bila backup terbaru
> 26 jam.

## Worker macet / antrean menumpuk

```bash
docker compose exec -T redis redis-cli LLEN rq:queue:default
docker compose logs --tail=200 worker
docker compose restart worker
# Job gagal berulang: periksa error_code rapat terkait di DB
docker compose exec -T postgres psql -U recaps -d recaps -c \
  "SELECT status, error_code, count(*) FROM meetings GROUP BY 1,2 ORDER BY 3 DESC;"
```

`queue_length` > 20 selama 10 menit = alert. Rapat `processing`
> 2 jam ditandai `failed` oleh watchdog; bila banyak, cari akar
masalah (model ASR gagal muat, disk penuh, LLM timeout) sebelum
mengantrekan ulang manual.

## Disk penuh

```bash
df -h / && docker system df
docker image prune -f                    # image lama tak terpakai
ls -lt /backups | head                   # retensi backup bekerja?
docker compose exec -T postgres psql -U recaps -d recaps -c \
  "SELECT pg_size_pretty(pg_database_size('recaps'));"
```

Jangan menghapus volume `pgdata`/`redisdata`/`caddy_data`. Audio di
object storage mengikuti retensi; tumpukan audio biasanya berarti job
cleanup/retensi tidak berjalan — periksa log worker.

## Rotasi secret

| Secret | Cara |
| --- | --- |
| Password DB | `ALTER USER recaps PASSWORD '...'` di Postgres, samakan `.env` (`DATABASE_URL`) + `.env.db`, `docker compose up -d` |
| API key LLM | Ganti di dashboard penyedia, perbarui `LLM_API_KEY` di `.env`, restart api+worker, cabut kunci lama |
| Sesi pengguna | Hapus baris `sessions` (semua pengguna login ulang): `DELETE FROM sessions;` |
| Token extension bocor | Cabut per token: `UPDATE api_tokens SET revoked_at=now() WHERE id='...';` |
| Kunci SSH deploy | Buat keypair baru, pasang public key di VPS, ganti secret `DEPLOY_SSH_KEY` di GitHub, hapus public key lama |
| Stripe/Google/SMTP | Rotasi di dashboard masing-masing, perbarui `.env`, restart api |

Setelah rotasi: `chmod 600 .env .env.web .env.db`, smoke test, catat
tanggal rotasi di post-mortem/catatan operasi (tanpa nilai secret).

## Hapus data satu pengguna secara manual

Jalur normal adalah tombol hapus akun (`DELETE /me`). Manual hanya
bila pengguna tidak bisa mengakses akun dan identitasnya terverifikasi:

```bash
# 1. Ambil daftar kunci storage DULU (sebelum baris DB hilang).
docker compose exec -T postgres psql -U recaps -d recaps -c \
  "SELECT audio_key FROM meetings WHERE user_id='<uuid>' AND audio_key IS NOT NULL;"
docker compose exec -T postgres psql -U recaps -d recaps -c \
  "SELECT file_key FROM documents WHERE user_id='<uuid>' AND file_key IS NOT NULL;"
# 2. Hapus objek-objek itu dari bucket (aws/rclone/mc sesuai penyedia).
# 3. Baru hapus pengguna; tabel anak ikut CASCADE.
docker compose exec -T postgres psql -U recaps -d recaps -c \
  "DELETE FROM users WHERE id='<uuid>';"
# 4. Verifikasi tidak ada sisa.
docker compose exec -T postgres psql -U recaps -d recaps -c \
  "SELECT count(*) FROM meetings WHERE user_id='<uuid>';"
```

Catat permintaan + penyelesaian (tanpa isi data) untuk jejak audit.
Cadangan lama memuat data sampai retensi backup lewat (maks. 14 hari
lokal + retensi remote) — sampaikan jangka itu ke pengguna.

## Biaya LLM melonjak

Cek `usage_events` per pengguna hari ini, alert anggaran harian,
turunkan sementara batas pertanyaan / matikan fitur mahal lewat env,
lalu cari penyebab (loop retry, prompt membengkak, penyalahgunaan).
Angka biaya per menit rapat & per pertanyaan: engineering-notes.

## Siapa dihubungi dan bagaimana

- Operator/pemilik proyek: _(isi nama + kanal kontak operator)_
- Pengguna: halaman Status + email kontak di footer web.
- Insiden nyata: tulis post-mortem pendek (ringkasan, dampak,
  kronologi, akar masalah, yang berjalan baik, yang salah, tindakan
  perbaikan + siapa + kapan) dan tautkan dari halaman Status.
