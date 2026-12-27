#!/usr/bin/env bash
# Run in a disposable Linux container with PostgreSQL 16, age and rclone.
# Mount the repository at /src; this drill uses /tmp and needs no network.
set -euo pipefail
umask 077
mkdir -p /tmp/test/{bin,credentials,state,oci,tencent}
chown -R postgres:postgres /tmp/test
cd /tmp/test
cat > bin/docker <<'SH'
#!/bin/sh
test "$*" = "compose exec -T postgres pg_dump --no-owner --no-privileges -U recaps -Fc recaps" || exit 12
exec pg_dump -h /tmp --no-owner --no-privileges -U recaps -Fc recaps
SH
chmod 0700 bin/docker
cat > check <<'SH'
set -euo pipefail
export PATH=/tmp/test/bin:/usr/lib/postgresql/16/bin:$PATH
export CREDENTIALS_DIRECTORY=/tmp/test/credentials
export RECAPS_BACKUP_STATE_DIR=/tmp/test/state
export RECAPS_BACKUP_OCI=oracle:/tmp/test/oci
export RECAPS_BACKUP_TENCENT=tencent:/tmp/test/tencent
cat > "$CREDENTIALS_DIRECTORY/rclone.conf" <<'CONF'
[oracle]
type = local
[tencent]
type = local
CONF
age-keygen -o /tmp/test/age-id 2>/dev/null
age-keygen -y /tmp/test/age-id > "$CREDENTIALS_DIRECTORY/recipients"
initdb -D origin -U recaps -A trust --no-locale >/dev/null
pg_ctl -D origin -l db.log -o "-k /tmp -c listen_addresses=''" -w start >/dev/null
trap 'pg_ctl -D origin -m fast stop >/dev/null' EXIT
createdb -h /tmp -U recaps recaps
psql -h /tmp -U recaps -d recaps -X -v ON_ERROR_STOP=1 -q <<'SQL'
CREATE TABLE users(id integer PRIMARY KEY);
CREATE TABLE meetings(id integer PRIMARY KEY, owner_id integer REFERENCES users);
CREATE TABLE transcript_segments(id integer PRIMARY KEY, meeting_id integer REFERENCES meetings, content text);
INSERT INTO users VALUES (17);
INSERT INTO meetings VALUES (42,17);
INSERT INTO transcript_segments SELECT i,42,'fixture-'||i FROM generate_series(1,501) AS i;
SQL
started=$(date +%s)
bash /src/scripts/backup-offsite.sh
read -r stamp archive sha < state/last-success
test -n "$sha"
export PGHOST=/tmp PGUSER=recaps PGDATABASE=recaps
export RECAPS_RESTORE_RCLONE_CONFIG="$CREDENTIALS_DIRECTORY/rclone.conf"
export RECAPS_RESTORE_AGE_IDENTITY=/tmp/test/age-id
restore=/src/scripts/restore-offsite.sh
psql -d recaps -Xq -v ON_ERROR_STOP=1 -c 'CREATE ROLE recovery LOGIN'
snapshot() {
    psql -d "$1" -XAt -v ON_ERROR_STOP=1 -c \
      "select count(*) || ':' || min(m.owner_id) || ':' || encode(sha256(convert_to(string_agg(content,',' order by s.id),'UTF8')),'hex') from transcript_segments s join meetings m on m.id=s.meeting_id"
}
snapshot recaps > origin.stats
grep -q '^501:17:' origin.stats
psql -d recaps -Xq -v ON_ERROR_STOP=1 -c "INSERT INTO transcript_segments VALUES (502,42,'after backup')"
for dest in oci tencent; do
    db="recaps_restore_$dest"
    remote=oracle
    if [[ "$dest" == tencent ]]; then remote=tencent; fi
    createdb --owner=recovery "$db"
    PGUSER=recovery bash "$restore" "$remote:/tmp/test/$dest" "$archive" "$db"
    snapshot "$db" > "$dest.stats"
    cmp origin.stats "$dest.stats"
    [[ "$(psql -d "$db" -XAt -c "SELECT tableowner FROM pg_tables WHERE schemaname='public' GROUP BY tableowner")" == recovery ]]
    printf '%s local target restored 501 rows and ownership\n' "$dest"
done
grep -q '^502:17:' <(snapshot recaps)
printf 'Both restores matched in %s seconds after export start\n' "$(( $(date +%s) - started ))"

expect_failure() {
    expected="$1"
    shift
    result=0
    bash "$restore" "$@" || result=$?
    [[ "$result" == "$expected" ]]
}
createdb recaps_restore_rejected
expect_failure 2 oracle:/tmp/test/oci "$archive" recaps
expect_failure 2 oracle:/tmp/test/oci "../$archive" recaps_restore_rejected
expect_failure 5 oracle:/tmp/test/oci "$archive" recaps_restore_oci
cmp origin.stats <(snapshot recaps_restore_oci)
expect_failure 3 oracle:/tmp/test/missing "$archive" recaps_restore_rejected
mkdir tampered
cp "oci/$archive" "oci/$archive.sha256" tampered/
printf x >> "tampered/$archive"
expect_failure 3 oracle:/tmp/test/tampered "$archive" recaps_restore_rejected
printf '%s  %s\n' "$sha" "../$archive" > "tampered/$archive.sha256"
expect_failure 3 oracle:/tmp/test/tampered "$archive" recaps_restore_rejected
age-keygen -o /tmp/test/wrong-id 2>/dev/null
RECAPS_RESTORE_AGE_IDENTITY=/tmp/test/wrong-id expect_failure 4 oracle:/tmp/test/oci "$archive" recaps_restore_rejected
[[ "$(psql -d recaps_restore_rejected -XAt -c "SELECT count(*) FROM pg_tables WHERE schemaname='public'")" == 0 ]]
[[ -z "$(find /tmp -maxdepth 1 -type d -name 'recaps-restore-*' -user postgres -print -quit)" ]]
printf 'Rejected restore cases left the database and temporary files clean\n'
cp state/last-success previous
touch blocked
export RECAPS_BACKUP_TENCENT=tencent:/tmp/test/blocked/objects
if bash /src/scripts/backup-offsite.sh; then exit 31; fi
cmp previous state/last-success
[[ $(find oci -name '*.sha256' | wc -l) -eq 1 ]]
[[ $(find state -maxdepth 1 -type f | wc -l) -eq 2 ]]
printf 'Failure preserved last verified receipt and published no new checksum\n'

mkdir oci_upload tencent_upload
export RECAPS_BACKUP_OCI=oracle:/tmp/test/oci_upload
export RECAPS_BACKUP_TENCENT=tencent:/tmp/test/tencent_upload
export RECAPS_BACKUP_MODE=upload-only
export RECAPS_BACKUP_MAX_BYTES=1
if bash /src/scripts/backup-offsite.sh; then exit 32; fi
[[ -z "$(find oci_upload tencent_upload -type f -print -quit)" && ! -e state/last-upload ]]
cat > bin/rclone <<'UPLOAD'
#!/bin/sh
test "$1" = "--config" && test "$3" = "copyto" || {
  touch /tmp/test/unexpected_uploader_command
  exit 41
}
exec /usr/bin/rclone "$@"
UPLOAD
chmod 0700 bin/rclone
export RECAPS_BACKUP_MAX_BYTES=1048576
bash /src/scripts/backup-offsite.sh
cmp previous state/last-success
read -r stamp uploaded sha < state/last-upload
[[ "$archive" != "$uploaded" && ! -e unexpected_uploader_command ]]
unlink bin/rclone
printf -v wrong_digest '%064d' 0
RECAPS_RESTORE_EXPECTED_SHA256="$wrong_digest" expect_failure 3 oracle:/tmp/test/oci_upload "$uploaded" recaps_restore_rejected
export RECAPS_RESTORE_EXPECTED_SHA256="$sha"
for dest in oci_upload tencent_upload; do
    db="recaps_restore_$dest"
    remote=oracle
    if [[ "$dest" == tencent_upload ]]; then remote=tencent; fi
    createdb --owner=recovery "$db"
    PGUSER=recovery bash "$restore" "$remote:/tmp/test/$dest" "$uploaded" "$db"
    cmp <(snapshot recaps) <(snapshot "$db")
done
printf 'Upload-only mode respected the byte limit, preserved last-success and restored both uploads using a separate reader invocation\n'

cp state/last-upload previous-upload
export RECAPS_BACKUP_TENCENT=tencent:/tmp/test/blocked/objects
if bash /src/scripts/backup-offsite.sh; then exit 33; fi
cmp previous-upload state/last-upload
cmp previous state/last-success
[[ $(find oci_upload -name '*.sha256' | wc -l) -eq 1 ]]
SH
chown postgres:postgres bin/docker check
runuser -u postgres -- bash check
