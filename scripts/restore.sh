#!/usr/bin/env bash
# Restore dump Postgres hasil scripts/backup.sh.
# Pakai: ./scripts/restore.sh /backups/recaps-2026-01-31-0315.dump [nama-db]
# Tentukan database tujuan sebagai argumen kedua.
# PERINGATAN: --clean menghapus objek yang ada di database tujuan.
# Untuk latihan restore bulanan, pulihkan ke DB kosong terpisah:
#   ./scripts/restore.sh dump.dump recaps_restore_test
set -euo pipefail

DUMP="${1:?pakai: restore.sh <file.dump> [nama-db]}"
DB="${2:?tentukan nama database tujuan secara eksplisit}"
[[ "$DB" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || exit 2

[ -f "$DUMP" ] || { echo "file tidak ditemukan: $DUMP" >&2; exit 1; }

echo "Memulihkan $DUMP ke database '$DB' ..."
if [ -n "${PGHOST:-}" ]; then
  pg_restore -h "$PGHOST" -U "${PGUSER:-recaps}" -d "$DB" --single-transaction --clean --if-exists "$DUMP"
else
  # Buat DB tujuan bila belum ada (untuk latihan restore), lalu restore.
  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U recaps -tc \
    "SELECT 1 FROM pg_database WHERE datname = '$DB'" | grep -q 1 \
    || docker compose exec -T postgres createdb -U recaps "$DB"
  docker compose exec -T postgres pg_restore -U recaps -d "$DB" --single-transaction --clean --if-exists < "$DUMP"
fi

echo "Restore selesai. Pemeriksaan cepat (jumlah baris tabel inti):"
if [ -n "${PGHOST:-}" ]; then
  psql -v ON_ERROR_STOP=1 -h "$PGHOST" -U "${PGUSER:-recaps}" -d "$DB" -c \
    "SELECT 'users' t, count(*) FROM users UNION ALL SELECT 'meetings', count(*) FROM meetings UNION ALL SELECT 'transcript_segments', count(*) FROM transcript_segments;"
else
  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U recaps -d "$DB" -c \
    "SELECT 'users' t, count(*) FROM users UNION ALL SELECT 'meetings', count(*) FROM meetings UNION ALL SELECT 'transcript_segments', count(*) FROM transcript_segments;"
fi
echo "Catat tanggal + durasi restore ini di docs/runbook.md (latihan bulanan)."
