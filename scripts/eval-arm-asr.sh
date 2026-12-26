#!/usr/bin/env bash
# Opt in on the public ARM runner after smoke-arm64.sh. No accounts or user audio.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "$(uname -m)" == aarch64 ]]
model="$(mktemp -d)"
deps="$(mktemp -d)"
chmod 755 "$model" "$deps"
size=${1:-base}
case "$size" in
  base)
    rev=ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66
    config=56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a
    weights=d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9 ;;
  small)
    rev=536b0662742c02347bc0e980a01041f333bce120
    config=b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828
    weights=3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671 ;;
  *) exit 2 ;;
esac
echo "Whisper $size $rev"
for file in config.json model.bin tokenizer.json vocabulary.txt; do
  curl -fsSL --retry 3 --max-time 120 --proto '=https' \
    "https://huggingface.co/Systran/faster-whisper-$size/resolve/$rev/$file" -o "$model/$file"
done
(cd "$model" && sha256sum -c - <<EOF
$config  config.json
$weights  model.bin
fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab  tokenizer.json
34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913  vocabulary.txt
EOF
)
docker run --rm --user "$(id -u):$(id -g)" -v "$deps:/deps" recaps-api:arm-ci \
  uv pip install --no-cache --only-binary :all: --target /deps jiwer==4.0.0 espeakng-loader==0.2.4
for suite in extended holdout; do
  echo "Corpus $suite"
  docker run --rm --network none -e PYTHONPATH=/deps -e HF_HUB_OFFLINE=1 \
    -v "$deps:/deps:ro" -v "$model:/app/models/whisper-$size:ro" \
    -v "$PWD/apps/api/local_preview.py:/app/local_preview.py:ro" \
    -v "$PWD/eval/asr:/eval/asr:ro" recaps-api:arm-ci \
    python -B /eval/asr/synthetic.py --model-dir "/app/models/whisper-$size" "--$suite"
done
