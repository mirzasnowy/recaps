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
for dest in oci tencent; do
    (cd "$dest"; sha256sum -c "$archive.sha256" >/dev/null)
    age -d -i age-id -o "$dest.dump" "$dest/$archive"
    createdb -h /tmp -U recaps "$dest"
    pg_restore -h /tmp -U recaps -d "$dest" --single-transaction --exit-on-error "$dest.dump"
    psql -h /tmp -U recaps -d "$dest" -XAt -c \
      "select count(*) || ':' || min(m.owner_id) || ':' || md5(string_agg(content,',' order by s.id)) from transcript_segments s join meetings m on m.id=s.meeting_id" > "$dest.stats"
    grep -q '^501:17:' "$dest.stats"
    printf '%s local target restored 501 rows and ownership\n' "$dest"
done
cmp oci.stats tencent.stats
cmp oci.dump tencent.dump
printf 'Both restores matched in %s seconds after export start\n' "$(( $(date +%s) - started ))"
cp state/last-success previous
touch blocked
export RECAPS_BACKUP_TENCENT=tencent:/tmp/test/blocked/objects
if bash /src/scripts/backup-offsite.sh; then exit 31; fi
cmp previous state/last-success
[[ $(find oci -name '*.sha256' | wc -l) -eq 1 ]]
[[ $(find state -maxdepth 1 -type f | wc -l) -eq 2 ]]
printf 'Failure preserved last verified receipt and published no new checksum\n'
SH
chown postgres:postgres bin/docker check
runuser -u postgres -- bash check
