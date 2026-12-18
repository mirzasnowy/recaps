#!/usr/bin/env bash
# Naikkan lingkungan dev lokal (brief Bagian 5) dan cetak langkah berikut.
# Pakai: ./scripts/dev-up.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  cp .env.example .env
  echo ".env dibuat dari .env.example (periksa isinya)."
fi

docker compose -f docker-compose.dev.yml up -d
echo "Menunggu Postgres/Redis/MinIO sehat..."
docker compose -f docker-compose.dev.yml ps

cat <<'EOF'

Layanan dev naik:
  Postgres  localhost:5432  (recaps / recaps_dev)
  Redis     localhost:6379
  MinIO     localhost:9000  (konsol http://localhost:9001, minio / minio_dev_password)
  Bucket recaps-audio + CORS dibuat otomatis oleh service minio-init.

Langkah berikut (terminal terpisah):
  cd apps/api && uv sync && uv run alembic upgrade head
  cd apps/api && uv run uvicorn app.main:app --reload --port 8000
  cd apps/api && uv run rq worker default --url redis://localhost:6379/0
  cd apps/web && npm install && npm run dev

Cek: curl http://localhost:8000/healthz   # {"status":"ok"}
EOF
