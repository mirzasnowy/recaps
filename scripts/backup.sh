#!/usr/bin/env bash
# Backup Postgres harian (brief Bagian 15.5).
# Jadwalkan lewat cron di VPS, mis.:
#   15 3 * * * cd /opt/recaps && ./scripts/backup.sh >> /var/log/recaps-backup.log 2>&1
# Audio sengaja TIDAK dicadangkan (sementara menurut retensi, ADR 005).
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
# Tujuan rclone opsional, mis. remote:recaps-backups/ (enkripsi dengan
# rclone crypt / age sebelum unggah). Kosong = hanya salinan lokal.
RCLONE_DEST="${RCLONE_DEST:-}"
STAMP="$(date +%F-%H%M)"
OUT="$BACKUP_DIR/recaps-$STAMP.dump"

mkdir -p "$BACKUP_DIR"

if [ -n "${PGHOST:-}" ]; then
  # Mode langsung (mis. service backup di compose): pg_dump ke host DB.
  pg_dump -h "$PGHOST" -U "${PGUSER:-recaps}" -Fc "${PGDATABASE:-recaps}" > "$OUT"
elif docker compose ps postgres >/dev/null 2>&1; then
  docker compose exec -T postgres pg_dump -U recaps -Fc recaps > "$OUT"
else
  echo "Tidak bisa menjangkau Postgres: set PGHOST atau jalankan dari direktori compose." >&2
  exit 1
fi

echo "backup ditulis: $OUT ($(du -h "$OUT" | cut -f1))"

if [ -n "$RCLONE_DEST" ]; then
  rclone copy "$OUT" "$RCLONE_DEST"
  echo "diunggah ke $RCLONE_DEST"
fi

# Retensi lokal 14 hari (brief 15.5: 14 harian + 8 mingguan di remote).
find "$BACKUP_DIR" -name 'recaps-*.dump' -mtime +"$RETENTION_DAYS" -delete
echo "retensi lokal: dump > $RETENTION_DAYS hari dihapus"
