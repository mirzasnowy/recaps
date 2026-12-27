#!/usr/bin/env bash
# Generate and verify the same encrypted PostgreSQL dump at both off-host targets.
set -euo pipefail
umask 077
export LC_ALL=C

: "${RECAPS_BACKUP_STATE_DIR:=/var/lib/recaps-backup}"
: "${RECAPS_BACKUP_OCI:?Set the OCI backup remote and prefix}"
: "${RECAPS_BACKUP_TENCENT:?Set the Tencent backup remote and prefix}"
: "${CREDENTIALS_DIRECTORY:?Set the credential directory for age recipients and rclone config}"

recipients="$CREDENTIALS_DIRECTORY/recipients"
rclone_config="$CREDENTIALS_DIRECTORY/rclone.conf"
[[ -s "$recipients" && -s "$rclone_config" ]] || {
  echo 'backup credential files are missing' >&2
  exit 2
}

oracle="${RECAPS_BACKUP_OCI%/}"
tencent="${RECAPS_BACKUP_TENCENT%/}"
for destination in "$oracle" "$tencent"; do
  [[ "$destination" =~ ^[a-zA-Z0-9_-]+:[a-zA-Z0-9_./-]+$ &&
    "$destination" != *..* && "$destination" != */. ]] || {
    echo 'invalid backup remote or prefix' >&2
    exit 2
  }
done
[[ "${oracle%%:*}" != "${tencent%%:*}" ]] || {
  echo 'configure two distinct backup remotes' >&2
  exit 2
}

[[ -d "$RECAPS_BACKUP_STATE_DIR" ]]
exec 9>"$RECAPS_BACKUP_STATE_DIR/backup.lock"
flock -n 9 || {
  echo 'a backup is already running' >&2
  exit 1
}

staging="$(mktemp -d -- "$RECAPS_BACKUP_STATE_DIR/.upload-XXXXXXXX")"
trap 'rm -f -- "$staging/"*; rmdir -- "$staging"' EXIT
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
archive="recaps-$stamp-${staging##*-}.dump.age"

if ! docker compose exec -T postgres pg_dump --no-owner --no-privileges -U recaps -Fc recaps 2>/dev/null |
  age -R "$recipients" -o "$staging/$archive" 2>/dev/null; then
  echo 'encrypted database export failed' >&2
  exit 1
fi
[[ -s "$staging/$archive" ]]
digest="$(sha256sum "$staging/$archive" | cut -d' ' -f1)"
printf '%s  %s\n' "$digest" "$archive" > "$staging/$archive.sha256"

for target in oracle tencent; do
  destination="${!target}"
  if ! rclone --config "$rclone_config" copyto --immutable "$staging/$archive" "$destination/$archive" >/dev/null 2>&1 ||
    ! downloaded="$(rclone --config "$rclone_config" cat "$destination/$archive" 2>/dev/null | sha256sum | cut -d' ' -f1)" ||
    [[ "$downloaded" != "$digest" ]]; then
    printf 'backup upload or readback failed for %s\n' "$target" >&2
    exit 1
  fi
done

# Publish the verified checksum only after both encrypted objects match.
for target in oracle tencent; do
  destination="${!target}"
  if ! rclone --config "$rclone_config" copyto --immutable "$staging/$archive.sha256" "$destination/$archive.sha256" >/dev/null 2>&1 ||
    ! downloaded="$(rclone --config "$rclone_config" cat "$destination/$archive.sha256" 2>/dev/null)" ||
    [[ "$downloaded" != "$digest  $archive" ]]; then
    printf 'backup checksum publication failed for %s\n' "$target" >&2
    exit 1
  fi
done

printf '%s %s %s\n' "$stamp" "$archive" "$digest" > "$staging/last-success"
mv -fT -- "$staging/last-success" "$RECAPS_BACKUP_STATE_DIR/last-success"
echo 'encrypted database backup verified at both destinations'
