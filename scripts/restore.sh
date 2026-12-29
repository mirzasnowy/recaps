#!/usr/bin/env bash
# Restore dump Postgres hasil scripts/backup.sh.
# Pakai: ./scripts/restore.sh /backups/recaps-2026-01-31-0315.dump [nama-db]
# Tentukan database tujuan sebagai argumen kedua.
# Restore hanya ke database kosong, tanpa --clean atau penggantian data.
# Untuk latihan restore bulanan, pulihkan ke DB kosong terpisah:
#   ./scripts/restore.sh dump.dump recaps_restore_test
set -euo pipefail

DUMP="${1:?pakai: restore.sh <file.dump> [nama-db]}"
DB="${2:?tentukan nama database tujuan secara eksplisit}"
restore_options=(--single-transaction)
if [[ $# -eq 3 && "$3" == "--portable" ]]; then
  # Keep the restore role as the owner and avoid replaying grants from the source.
  restore_options+=(--no-owner --no-privileges)
elif [[ $# -ne 2 ]]; then
  echo 'Usage: restore.sh DUMP DATABASE [--portable]' >&2
  exit 2
fi
[[ "$DB" =~ ^[A-Za-z_][A-Za-z0-9_]{0,62}$ ]] || exit 2

[ -f "$DUMP" ] || { echo "file tidak ditemukan" >&2; exit 1; }
if [[ "$DB" == "${PGDATABASE:-${POSTGRES_DB:-recaps}}" || "$DB" == recaps || "$DB" == postgres || "$DB" == template* ]]; then
  echo "DB aktif atau sistem ditolak" >&2
  exit 2
fi
expected="$(cat "$DUMP.sha256")"
[[ "$expected" =~ ^[0-9a-f]{64}$ ]] && [[ "$(sha256sum "$DUMP" | cut -d' ' -f1)" == "$expected" ]] || {
  echo "Checksum backup tidak cocok" >&2
  exit 3
}
empty="SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema' AND c.relkind IN ('r','v','m','p','f','S')"

echo "Memulihkan $DUMP ke database '$DB' ..."
if [ -n "${PGHOST:-}" ]; then
  [[ "$(psql -XAt -v ON_ERROR_STOP=1 -h "$PGHOST" -U "${PGUSER:-recaps}" -d "$DB" -c "$empty")" == 0 ]] || exit 4
  pg_restore -h "$PGHOST" -U "${PGUSER:-recaps}" -d "$DB" "${restore_options[@]}" "$DUMP"
else
  # Buat DB tujuan bila belum ada (untuk latihan restore), lalu restore.
  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U recaps -tc \
    "SELECT 1 FROM pg_database WHERE datname = '$DB'" | grep -q 1 \
    || docker compose exec -T postgres createdb -U recaps "$DB"
  [[ "$(docker compose exec -T postgres psql -XAt -v ON_ERROR_STOP=1 -U recaps -d "$DB" -c "$empty")" == 0 ]] || exit 4
  docker compose exec -T postgres pg_restore -U recaps -d "$DB" "${restore_options[@]}" < "$DUMP"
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
