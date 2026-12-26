# Image API/stream/worker Recaps. Perintah dipilih di docker-compose:
#   api:    uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
#   stream: uvicorn app.stream:app --host 0.0.0.0 --port 8001
#   worker: rq worker default --url redis://redis:6379/0 --with-scheduler
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_SYSTEM_PYTHON=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

# uv untuk instalasi dependensi yang cepat dan terkunci versi minimum pyproject.
RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml uv.lock prices.yaml alembic.ini ./
COPY app ./app
COPY migrations ./migrations

# Instal paket + extra [ml] (faster-whisper, sherpa-onnx, ONNX embedding),
# terkunci persis uv.lock.
RUN uv sync --frozen --extra ml --no-dev
ENV PATH="/app/.venv/bin:$PATH"

RUN useradd --create-home --uid 10001 recaps \
    && mkdir -p /app/data/storage /app/models \
    && chown -R recaps:recaps /app
USER recaps

EXPOSE 8000 8001
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
