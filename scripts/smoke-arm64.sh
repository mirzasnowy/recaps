#!/usr/bin/env bash
# Ephemeral public GitHub runner only. No host ports, registry push or production credentials.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "$(uname -m)" == aarch64 ]]
api=recaps-api:arm-ci
web=recaps-web:arm-ci
docker build -t "$api" apps/api
docker build -t "$web" apps/web
for image in "$api" "$web"; do
  test "$(docker image inspect --format '{{.Architecture}}' "$image")" = arm64
done
docker run --rm --network none "$api" python -c '
import platform, faster_whisper, ctranslate2, onnxruntime, sherpa_onnx
from app.jobs import process_meeting
assert platform.machine() == "aarch64"
assert "int8" in ctranslate2.get_supported_compute_types("cpu")
assert "CPUExecutionProvider" in onnxruntime.get_available_providers()
print("native ARM64 ASR libraries and worker imports OK")
'
docker network create --internal arm-smoke
docker run -d --network arm-smoke --name db -e POSTGRES_DB=recaps -e POSTGRES_USER=recaps \
  -e POSTGRES_PASSWORD=ci_only pgvector/pgvector:pg16
docker run -d --network arm-smoke --name cache redis:7-alpine redis-server --requirepass ci_only
for attempt in {1..40}; do
  if docker exec db pg_isready -h 127.0.0.1 -U recaps -d recaps; then break; fi
  sleep 1
done
envs=(--network arm-smoke -e APP_ENV=dev -e S3_ENDPOINT=local -e QUEUE_MODE=rq
  -e DATABASE_URL=postgresql+psycopg://recaps:ci_only@db/recaps
  -e REDIS_URL=redis://:ci_only@cache:6379/0)
docker run --rm "${envs[@]}" "$api" alembic upgrade head
docker run -d --name api "${envs[@]}" "$api"
docker run -d --name stream "${envs[@]}" "$api" uvicorn app.stream:app --host 0.0.0.0 --port 8001
docker run -d --name web --network arm-smoke "$web"
for url in http://api:8000/healthz http://api:8000/readyz http://stream:8001/healthz http://web:3000/; do
  echo "Probing $url"
  docker exec api curl --silent --show-error --fail --retry 12 --retry-delay 2 --retry-connrefused \
    --max-time 12 --output /dev/null --write-out '%{http_code}\n' "$url"
done
docker exec api python -c '
import os, operator
from redis import Redis
from rq import Queue
connection=Redis.from_url(os.environ["REDIS_URL"])
Queue(connection=connection).enqueue(operator.add, 17, 25, job_id="arm-smoke")
'
docker run --rm "${envs[@]}" "$api" sh -ec 'rq worker default --url "$REDIS_URL" --burst'
docker exec api python -c '
import os
from redis import Redis
from rq.job import Job
job=Job.fetch("arm-smoke",connection=Redis.from_url(os.environ["REDIS_URL"]))
assert job.return_value() == 42
print("ARM64 PostgreSQL migration, API, stream, web, Redis and RQ smoke passed")
'
