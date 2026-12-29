#!/usr/bin/env bash
# Backup Postgres harian (brief Bagian 15.5).
# Jalankan via docker compose --profile backup run --rm backup.
# Audio sengaja TIDAK dicadangkan (sementara menurut retensi, ADR 005).
set -euo pipefail
umask 077

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
# Tujuan rclone opsional, mis. remote:recaps-backups/ (enkripsi dengan
# rclone crypt / age sebelum unggah). Kosong = hanya salinan lokal.
RCLONE_DEST="${RCLONE_DEST:-}"
STAMP="$(date -u +%F-%H%M%S)"
OUT="$BACKUP_DIR/recaps-$STAMP.dump"

mkdir -p "$BACKUP_DIR"
PART="$(mktemp "$BACKUP_DIR/.recaps-XXXXXX")"
trap 'rm -f -- "$PART"' EXIT
[[ "$RETENTION_DAYS" =~ ^[1-9][0-9]*$ ]] || exit 2

if [ -n "${PGHOST:-}" ]; then
  export PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD:-}}"
  pg_dump -h "$PGHOST" -U "${PGUSER:-${POSTGRES_USER:-recaps}}" -Fc \
    "${PGDATABASE:-${POSTGRES_DB:-recaps}}" > "$PART"
  pg_restore --list "$PART" >/dev/null
elif docker compose ps postgres >/dev/null 2>&1; then
  docker compose exec -T postgres pg_dump -U recaps -Fc recaps > "$PART"
  docker compose exec -T postgres pg_restore --list < "$PART" >/dev/null
else
  echo "Tidak bisa menjangkau Postgres: set PGHOST atau jalankan dari direktori compose." >&2
  exit 1
fi

test -s "$PART"
# Create without replacing a dump from another job in the same second.
ln -- "$PART" "$OUT"
sha256sum "$OUT" | cut -d' ' -f1 > "$OUT.sha256"
echo "backup ditulis: $OUT ($(du -h "$OUT" | cut -f1))"

if [ -n "$RCLONE_DEST" ]; then
  rclone copy "$OUT" "$RCLONE_DEST"
  rclone copy "$OUT.sha256" "$RCLONE_DEST"
  echo "dump dan checksum disalin"
fi

# Retensi lokal 14 hari (brief 15.5: 14 harian + 8 mingguan di remote).
find "$BACKUP_DIR" \( -name 'recaps-*.dump' -o -name 'recaps-*.dump.sha256' \) -mtime +"$RETENTION_DAYS" -delete
echo "retensi lokal: dump > $RETENTION_DAYS hari dihapus"
