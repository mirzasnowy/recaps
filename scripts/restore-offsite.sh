#!/usr/bin/env bash
# Restore one explicit, verified archive using an off-host read identity.
set -euo pipefail
umask 077
export LC_ALL=C

[[ $# -eq 3 ]] || { echo 'Usage: restore-offsite.sh REMOTE:PREFIX ARCHIVE RESTORE_DB' >&2; exit 2; }
remote="${1%/}"
archive="$2"
database="$3"
: "${PGHOST:?Set PGHOST to the isolated restore server}"
: "${RECAPS_RESTORE_RCLONE_CONFIG:?Set the config for the read-only restore remote}"
: "${RECAPS_RESTORE_AGE_IDENTITY:?Set the path to the off-host age identity}"

[[ "$remote" =~ ^[a-zA-Z0-9_-]+:[a-zA-Z0-9_./-]+$ && "$remote" != *..* && "$remote" != */. ]] ||
  { echo 'Invalid restore remote or prefix' >&2; exit 2; }
[[ "$archive" =~ ^recaps-[0-9]{8}T[0-9]{6}Z-[A-Za-z0-9]{8}\.dump\.age$ ]] ||
  { echo 'Invalid archive name' >&2; exit 2; }
[[ "$database" =~ ^recaps_restore_[a-z0-9_]{1,48}$ && "$database" != "${PGDATABASE:-${POSTGRES_DB:-recaps}}" ]] ||
  { echo 'Use an existing empty recaps_restore_* database on the isolated server' >&2; exit 2; }
[[ -s "$RECAPS_RESTORE_RCLONE_CONFIG" && -s "$RECAPS_RESTORE_AGE_IDENTITY" ]] ||
  { echo 'Restore config or identity missing' >&2; exit 2; }
expected_digest="${RECAPS_RESTORE_EXPECTED_SHA256:-}"
[[ -z "$expected_digest" || "$expected_digest" =~ ^[0-9a-f]{64}$ ]] ||
  { echo 'Invalid SHA-256 from the backup receipt' >&2; exit 2; }

started_ms="$(date +%s%3N)"
scratch="$(mktemp -d -- "${TMPDIR:-/tmp}/recaps-restore-XXXXXXXX")"
trap 'rm -f -- "$scratch/checksum" "$scratch/archive.age" "$scratch/verified.dump" "$scratch/verified.dump.sha256"; rmdir -- "$scratch"' EXIT

rclone --config "$RECAPS_RESTORE_RCLONE_CONFIG" copyto "$remote/$archive.sha256" "$scratch/checksum" 2>/dev/null ||
  { echo 'Cannot download the archive checksum' >&2; exit 3; }
[[ "$(wc -c < "$scratch/checksum")" -eq $(( 64 + 2 + ${#archive} + 1 )) ]] ||
  { echo 'Invalid archive checksum record' >&2; exit 3; }
read -r checksum checksum_name < "$scratch/checksum"
[[ "$checksum" =~ ^[0-9a-f]{64}$ && "$checksum_name" == "$archive" &&
   "$(cat "$scratch/checksum")" == "$checksum  $archive" ]] ||
  { echo 'Invalid archive checksum record' >&2; exit 3; }
[[ -z "$expected_digest" || "$checksum" == "$expected_digest" ]] ||
  { echo 'Archive checksum differs from the backup receipt' >&2; exit 3; }

rclone --config "$RECAPS_RESTORE_RCLONE_CONFIG" copyto "$remote/$archive" "$scratch/archive.age" 2>/dev/null ||
  { echo 'Cannot download the encrypted archive' >&2; exit 3; }
[[ "$(sha256sum "$scratch/archive.age" | cut -d ' ' -f1)" == "$checksum" ]] ||
  { echo 'Encrypted archive SHA-256 mismatch' >&2; exit 3; }
printf 'Encrypted download and checksum verified in %s ms\n' "$(( $(date +%s%3N) - started_ms ))"

age -d -i "$RECAPS_RESTORE_AGE_IDENTITY" -o "$scratch/verified.dump" "$scratch/archive.age" 2>/dev/null ||
  { echo 'Encrypted archive could not be authenticated and decrypted' >&2; exit 4; }
pg_restore --list "$scratch/verified.dump" >/dev/null 2>&1 ||
  { echo 'Decrypted archive is not a PostgreSQL dump' >&2; exit 4; }
sha256sum "$scratch/verified.dump" | cut -d ' ' -f1 > "$scratch/verified.dump.sha256"

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if ! bash "$script_dir/restore.sh" "$scratch/verified.dump" "$database" --portable > /dev/null 2>&1; then
  echo 'Database restore failed. Check the isolated target, PostgreSQL compatibility and dump schema.' >&2
  exit 5
fi
printf 'Database restored in %s ms from download start\n' "$(( $(date +%s%3N) - started_ms ))"
