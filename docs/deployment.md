# Deployment Recaps

Satu VPS + Docker Compose + Caddy (HTTPS otomatis), CI/CD GitHub
Actions → GHCR → SSH deploy. Brief teknis Bagian 15.

## 1. Menyiapkan VPS (hardening, brief 15.1)

1. Ubuntu LTS. Buat pengguna non-root dengan sudo.
2. SSH hanya dengan key: `PasswordAuthentication no` dan
   `PermitRootLogin no` di `/etc/ssh/sshd_config`, restart sshd.
3. Firewall hanya 22/80/443:
   `ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable`.
   Port Postgres/Redis tidak pernah terbuka ke luar (compose produksi
   hanya publish 80/443 lewat Caddy).
4. Pembaruan keamanan otomatis: paket `unattended-upgrades`.
5. Pasang Docker Engine + plugin Compose dari repo resmi Docker.
6. Buat direktori deploy + pengguna deploy khusus (key SSH terpisah
   untuk CD, bukan key pribadi):

   ```bash
   sudo mkdir -p /opt/recaps /backups
   sudo chown "$USER" /opt/recaps /backups
   ```

## 2. DNS

- A record domain (mis. `recaps.example`) → IP VPS. AAAA bila IPv6 ada.
- `www` → CNAME ke domain utama (redirect ditangani bila perlu).
- Tunggu propagasi sebelum deploy pertama; Caddy meminta sertifikat
  Let's Encrypt otomatis saat domain sudah menunjuk ke VPS dan port
  80/443 terbuka.

## 3. File di server

```bash
cd /opt/recaps
git clone https://github.com/mirzasnowy/recaps.git .
cp .env.example .env && cp .env.web.example .env.web && cp .env.db.example .env.db
chmod 600 .env .env.web .env.db
```

Edit `.env` untuk produksi — yang paling sering salah:

- `RECAPS_DOMAIN=<domain asli>`
- `DATABASE_URL=postgresql+psycopg://recaps:<password>@postgres:5432/recaps`
  (host `postgres`, **bukan** localhost) dan password yang sama di `.env.db`.
- `REDIS_URL=redis://redis:6379/0`
- `PUBLIC_WEB_ORIGIN=https://<domain>`, `EXTENSION_ORIGIN=chrome-extension://<id>`
- Kredensial object storage prod (R2/B2), LLM, Google, Stripe test,
  SMTP, `SENTRY_DSN` sesuai yang dipakai.
- `APP_ENV=prod`, mode fallback tes (`*_MODE=fake/inline/local`) **mati**.

Deploy pertama manual:

```bash
TAG=latest docker compose pull
docker compose run --rm migrate     # alembic upgrade head
docker compose up -d
curl -fsS https://$RECAPS_DOMAIN/healthz
BASE=https://$RECAPS_DOMAIN ./scripts/smoke.sh
```

## 4. Secrets GitHub (CD)

Settings → Secrets and variables → Actions:

| Secret | Isi |
| --- | --- |
| `DEPLOY_HOST` | Host/IP VPS |
| `DEPLOY_USER` | Pengguna SSH deploy |
| `DEPLOY_SSH_KEY` | Private key khusus deploy (public key di `~/.ssh/authorized_keys` VPS) |
| `DEPLOY_PATH` | Opsional, default `/opt/recaps` |

Tanpa ketiga secret pertama, job deploy di `cd.yml` **dilewati dengan
notice** (image tetap terbit ke GHCR). Job deploy memakai environment
`production` — aktifkan required reviewers di Settings → Environments
bila ingin persetujuan manual sebelum deploy. Image GHCR: pastikan
package `recaps-api`/`recaps-web` bisa ditarik VPS (publik, atau
`docker login ghcr.io` di VPS dengan token read:packages).

Alur CD: push `main`/tag `v*` → build+push image tag `sha-<pendek>`
(+ `latest` dari main, + tag versi) → SSH ke VPS → `docker compose
pull` → `migrate` (alembic upgrade head) → `up -d` → smoke `/healthz`.

Branch protection `main` (PR wajib, CI hijau, squash merge) diatur di
GitHub Settings — lihat CONTRIBUTING.md; tidak bisa dari file repo.

## 5. Backup & restore drill

```bash
# Cron harian di VPS (03:15):
15 3 * * * cd /opt/recaps && RCLONE_DEST=remote:recaps-backups/ ./scripts/backup.sh >> /var/log/recaps-backup.log 2>&1
```

- `scripts/backup.sh`: pg_dump -Fc ke `/backups`, unggah rclone
  opsional (enkripsi dengan rclone crypt/age; bucket berbeda dari data
  utama), retensi lokal 14 hari (target remote: 14 harian + 8 mingguan).
- Audio tidak di-backup (ADR 005).
- **Restore drill bulanan**: `./scripts/restore.sh <dump-terbaru>
  recaps_restore_test`, verifikasi baris + satu transkrip, catat
  tanggal/durasi di `docs/runbook.md`.
- Alert bila backup terbaru > 26 jam.

## 6. Rollback

```bash
cd /opt/recaps
TAG=<tag-sebelumnya> docker compose pull
TAG=<tag-sebelumnya> docker compose up -d
curl -fsS https://$RECAPS_DOMAIN/healthz
```

Aturan migrasi aman: jangan menghapus/mengganti nama kolom dalam rilis
yang sama dengan kode yang berhenti memakainya — tambah dulu (rilis 1),
ganti kode (rilis 2), hapus (rilis 3). Dengan begitu rollback image
tetap aman; migrasi tidak di-rollback otomatis.

## 7. Checklist sebelum membuka ke pengguna

- [ ] HTTPS valid, domain sendiri, redirect www.
- [ ] Backup harian berjalan + satu restore teruji & tercatat.
- [ ] Monitoring/alert aktif (uptime, error, antrean, disk, biaya).
- [ ] Rate limit + kuota bekerja; banner persetujuan di semua jalur rekam.
- [ ] Privasi + Syarat terpublikasi dan menyebut nama penyedia LLM asli.
- [ ] Ekspor + hapus data berfungsi; tes isolasi antar pengguna lolos.
- [ ] README, arsitektur, runbook, engineering-notes siap.
- [ ] Kanal feedback/kontak tersedia; halaman Status hidup.
