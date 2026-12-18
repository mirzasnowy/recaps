#!/usr/bin/env bash
# Smoke end-to-end (brief 16.1): register -> buat rapat -> upload wav
# contoh -> complete -> poll sampai done -> ask. Dijalankan setelah deploy.
# Pakai: BASE=https://recaps.example ./scripts/smoke.sh [file.wav]
# Tanpa file wav, dibuat wav senyap 2 detik (python3 stdlib).
# Butuh: curl, python3. jq dipakai bila ada, tidak wajib.
set -euo pipefail

BASE="${BASE:-http://localhost:8000}"
API="$BASE/api/v1"
EMAIL="smoke-$(date +%s)-$RANDOM@example.com"
PASSWORD="smoke-password-123"
WAV="${1:-}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
COOKIES="$TMP/cookies.txt"

json_get() { # json_get <file> <kunci>  (kunci boleh bertitik, mis. error.code)
  python3 - "$1" "$2" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
for part in sys.argv[2].split("."):
    data = data[part]
print(data)
PY
}

echo "== healthz =="
curl -fsS "$BASE/healthz" | tee "$TMP/health.json"; echo

if [ -z "$WAV" ]; then
  WAV="$TMP/contoh.wav"
  python3 - "$WAV" <<'PY'
import math, struct, sys, wave
# Nada 440 Hz 2 detik, 16 kHz mono s16le: cukup untuk jalur pipeline.
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
    frames = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 16000)))
        for i in range(32000)
    )
    w.writeframes(frames)
PY
fi
SIZE="$(stat -c%s "$WAV" 2>/dev/null || stat -f%z "$WAV")"

echo "== register $EMAIL =="
curl -fsS -c "$COOKIES" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" \
  "$API/auth/register" > "$TMP/register.json" \
  || curl -fsS -c "$COOKIES" -H 'Content-Type: application/json' \
       -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" \
       "$API/auth/login" > "$TMP/register.json"
echo "ok"

echo "== buat rapat =="
curl -fsS -b "$COOKIES" -H 'Content-Type: application/json' \
  -d '{"title":"Smoke test","source":"upload","language":"auto","use_kb":true}' \
  "$API/meetings" > "$TMP/meeting.json"
MEETING_ID="$(json_get "$TMP/meeting.json" id)"
echo "meeting_id=$MEETING_ID"

echo "== minta URL upload + unggah =="
curl -fsS -b "$COOKIES" -H 'Content-Type: application/json' \
  -d "{\"filename\":\"contoh.wav\",\"content_type\":\"audio/wav\",\"size_bytes\":$SIZE}" \
  "$API/meetings/$MEETING_ID/upload-url" > "$TMP/upload.json"
UPLOAD_URL="$(json_get "$TMP/upload.json" url)"
curl -fsS -X PUT -H 'Content-Type: audio/wav' --data-binary "@$WAV" "$UPLOAD_URL" >/dev/null
echo "terunggah $SIZE byte"

echo "== complete-upload =="
curl -fsS -b "$COOKIES" -H 'Content-Type: application/json' -d '{}' \
  "$API/meetings/$MEETING_ID/complete-upload" > "$TMP/complete.json"
echo "ok"

echo "== poll status sampai done (maks ~5 menit) =="
STATUS=""
for _ in $(seq 1 100); do
  curl -fsS -b "$COOKIES" "$API/meetings/$MEETING_ID" > "$TMP/status.json"
  STATUS="$(json_get "$TMP/status.json" status)"
  echo "status=$STATUS"
  case "$STATUS" in
    done) break ;;
    failed) echo "SMOKE GAGAL: rapat failed" >&2; cat "$TMP/status.json" >&2; exit 1 ;;
  esac
  sleep 3
done
[ "$STATUS" = "done" ] || { echo "SMOKE GAGAL: timeout menunggu done" >&2; exit 1; }

echo "== ask (SSE) =="
curl -fsS -N -b "$COOKIES" -H 'Content-Type: application/json' \
  -d '{"question":"Apa isi rapat ini?","use_kb":true,"mode":"post"}' \
  "$API/meetings/$MEETING_ID/ask" | tee "$TMP/ask.sse"
grep -q 'event: done' "$TMP/ask.sse" || { echo "SMOKE GAGAL: ask tanpa event done" >&2; exit 1; }

echo "SMOKE OK (meeting_id=$MEETING_ID)"
