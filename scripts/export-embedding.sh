#!/usr/bin/env bash
# Export model embedding multilingual-e5-small ke ONNX (brief 9.4).
# Sekali jalan di laptop/CI; hasil di EMBED_MODEL_DIR (default
# ./models/multilingual-e5-small-onnx), tidak di-commit ke git.
# Butuh: optimum + onnxruntime + transformers (lihat apps/api).
set -euo pipefail

MODEL="${EMBED_MODEL:-intfloat/multilingual-e5-small}"
OUT="${EMBED_MODEL_DIR:-./models/multilingual-e5-small-onnx}"

if [ -f "$OUT/model.onnx" ]; then
  echo "Sudah ada $OUT/model.onnx — hapus dulu bila ingin export ulang."
  exit 0
fi

mkdir -p "$(dirname "$OUT")"
if command -v optimum-cli >/dev/null 2>&1; then
  optimum-cli export onnx --model "$MODEL" "$OUT"
elif command -v uv >/dev/null 2>&1 && [ -d apps/api ]; then
  (cd apps/api && uv run optimum-cli export onnx --model "$MODEL" "../../$OUT")
else
  echo "optimum-cli tidak ditemukan. Pasang: pip install 'optimum[onnxruntime]'" >&2
  exit 1
fi

echo "Model ONNX siap di $OUT"
echo "Set EMBED_MODEL_DIR=$OUT di .env, lalu jalankan tes penerimaan embedding (brief 9.4)."
