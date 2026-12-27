#!/usr/bin/env bash
# Send one encrypted PostgreSQL dump to both off-host targets.
set -euo pipefail
umask 077
export LC_ALL=C

: "${RECAPS_BACKUP_STATE_DIR:=/var/lib/recaps-backup}"
: "${RECAPS_BACKUP_OCI:?Set the OCI backup remote and prefix}"
: "${RECAPS_BACKUP_TENCENT:?Set the Tencent backup remote and prefix}"
: "${CREDENTIALS_DIRECTORY:?Set the credential directory for age recipients and rclone config}"

mode="${RECAPS_BACKUP_MODE:-verified}"
max_bytes="${RECAPS_BACKUP_MAX_BYTES:-0}"
receipt=last-success
upload_flags=(--immutable)
case "$mode" in
  verified) ;;
  upload-only)
    receipt=last-upload
    upload_flags+=(--ignore-checksum --retries 1 --low-level-retries 1)
    ;;
  *) echo 'Invalid backup mode' >&2; exit 2 ;;
esac
if [[ ! "$max_bytes" =~ ^(0|[1-9][0-9]{0,11})$ ]] || [[ "$mode" == upload-only && "$max_bytes" == 0 ]]; then
  echo 'Set a positive backup byte limit for upload-only mode' >&2
  exit 2
fi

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
archive_bytes="$(wc -c < "$staging/$archive")"
if (( max_bytes > 0 && archive_bytes > max_bytes )); then
  echo 'Encrypted dump exceeds the upload byte limit' >&2
  exit 1
fi
digest="$(sha256sum "$staging/$archive" | cut -d' ' -f1)"
printf '%s  %s\n' "$digest" "$archive" > "$staging/$archive.sha256"

upload() {
  rclone --config "$rclone_config" copyto "${upload_flags[@]}" "$staging/$1" "$2/$1" >/dev/null 2>&1
}

for target in oracle tencent; do
  destination="${!target}"
  if ! upload "$archive" "$destination"; then
    printf 'backup upload failed for %s\n' "$target" >&2
    exit 1
  fi
  if [[ "$mode" == verified ]] &&
    { ! downloaded="$(rclone --config "$rclone_config" cat "$destination/$archive" 2>/dev/null | sha256sum | cut -d' ' -f1)" ||
      [[ "$downloaded" != "$digest" ]]; }; then
    printf 'backup readback failed for %s\n' "$target" >&2
    exit 1
  fi
done

# Publish checksums after both objects were uploaded. In verified mode both
# objects have also passed readback. Upload-only receipts require independent verification.
for target in oracle tencent; do
  destination="${!target}"
  if ! upload "$archive.sha256" "$destination"; then
    printf 'backup checksum publication failed for %s\n' "$target" >&2
    exit 1
  fi
  if [[ "$mode" == verified ]] &&
    { ! downloaded="$(rclone --config "$rclone_config" cat "$destination/$archive.sha256" 2>/dev/null)" ||
      [[ "$downloaded" != "$digest  $archive" ]]; }; then
    printf 'backup checksum readback failed for %s\n' "$target" >&2
    exit 1
  fi
done

printf '%s %s %s\n' "$stamp" "$archive" "$digest" > "$staging/$receipt"
mv -fT -- "$staging/$receipt" "$RECAPS_BACKUP_STATE_DIR/$receipt"
if [[ "$mode" == verified ]]; then
  echo 'encrypted database backup verified at both destinations'
else
  echo 'encrypted database backup uploaded to both destinations; readback pending'
fi
