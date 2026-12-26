#!/usr/bin/env bash
# Read-only compatibility check. Never migrate, restore or restart containers.
set -euo pipefail
dump="${1:?verified dump}"
restored="${2:?isolated restore database}"
target="${3:?one alembic revision from the candidate rollback image}"
[[ "${RELEASE_SHA:-}" =~ ^[a-f0-9]{40}$ && "${TAG:-}" == "sha-$RELEASE_SHA" ]] || exit 2
[[ "$restored" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ && "$restored" != "${PGDATABASE:-recaps}" ]] || exit 2
[[ "$target" =~ ^[a-zA-Z0-9_]+$ ]] || exit 2
expected="$(cat "$dump.sha256")"
[[ "$expected" =~ ^[0-9a-f]{64}$ && "$expected" == "$(sha256sum "$dump" | cut -d' ' -f1)" ]] || exit 3
revision() {
  if [[ -n "${PGHOST:-}" ]]; then
    psql -XAt -v ON_ERROR_STOP=1 -U "${PGUSER:-recaps}" -d "$1" -c 'SELECT version_num FROM alembic_version'
  else
    docker compose exec -T postgres psql -XAt -v ON_ERROR_STOP=1 -U recaps -d "$1" -c 'SELECT version_num FROM alembic_version'
  fi
}
live="$(revision "${PGDATABASE:-recaps}")"
copy="$(revision "$restored")"
if [[ "$live" != "$target" || "$copy" != "$target" ]]; then
  echo 'STOP: schema mismatch' >&2
  exit 5
fi
echo "Compatible schema $target, tag $TAG. No changes performed."
