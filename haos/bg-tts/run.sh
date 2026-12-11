#!/usr/bin/env bash
# Start the bgmtts Wyoming TTS server with options from the add-on configuration.
set -euo pipefail

get_opt() {
    python3 - "$1" "$2" <<'PYEOF'
import json
import sys

try:
    with open("/data/options.json") as f:
        opts = json.load(f)
except Exception:  # noqa: BLE001
    opts = {}
print(opts.get(sys.argv[1], sys.argv[2]))
PYEOF
}

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

VOICE=$(get_opt voice woman)
PORT=$(get_opt port 10300)
MODEL=$(lower "$(get_opt model all)")
MODEL_SIZE=$(lower "$(get_opt model_size full)")
SPEED=$(get_opt speed 1.0)
THREADS=$(get_opt threads 0)
DEBUG=$(get_opt debug false)
DISCOVER=$(get_opt discover true)

# Since bgmtts 0.3.2 there is a single 18 MB stress model and it is always used,
# so there is nothing to configure here (a leftover "stress" value in the stored
# options from an older version is simply ignored).

ARGS=(
    --uri "tcp://0.0.0.0:${PORT}"
    --voice "$VOICE"
    --models "$MODEL"
    --speed "$SPEED"
    --threads "$THREADS"
)
if [[ "$MODEL_SIZE" == "small" ]]; then
    ARGS+=(--bgmtts2-small --bgmtts3-small)
fi
if [[ "$DEBUG" == "true" ]]; then
    ARGS+=(--debug)
fi
if [[ "$DISCOVER" == "true" ]]; then
    ARGS+=(--discover)
fi

# --- where do the .onnx files come from? -----------------------------------
# Normally they are baked into the image at build time (GitHub Actions), which is
# what makes installs independent of the Hugging Face repos. Only when something
# is missing (a hand-built image, an incomplete mirror) fall back to downloading
# them into the add-on's persistent /data folder on first start.
MODELS_DIR="${BG_MODELS_DIR:-/usr/share/bgmodels}"

if [[ "$MODEL_SIZE" == "small" ]]; then
    BGMTTS2_FILES=(text.fp16.onnx decoder.mix.onnx)
    BGMTTS3_FILES=(bgmtts3/text.fp16.onnx bgmtts3/prosody.fp16.onnx bgmtts3/decoder.mix.onnx)
else
    BGMTTS2_FILES=(text.onnx decoder.onnx)
    BGMTTS3_FILES=(bgmtts3/text.onnx bgmtts3/prosody.onnx bgmtts3/decoder.onnx)
fi

# stress_small.onnx is byte identical in all repos; the image keeps one copy at the
# top level and a symlink for bgmtts3 (it reads it from its own subfolder)
REQUIRED=(stress_small.onnx)
case "$MODEL" in
    bgmtts)  REQUIRED+=(text.int8.onnx decoder.int8.onnx) ;;
    bgmtts2) REQUIRED+=("${BGMTTS2_FILES[@]}") ;;
    bgmtts3) REQUIRED+=(bgmtts3/stress_small.onnx bgmtts3/voices.json "${BGMTTS3_FILES[@]}") ;;
    all)     REQUIRED+=(text.int8.onnx decoder.int8.onnx "${BGMTTS2_FILES[@]}"
                        bgmtts3/stress_small.onnx bgmtts3/voices.json "${BGMTTS3_FILES[@]}") ;;
    *)       REQUIRED+=(text.int8.onnx decoder.int8.onnx "${BGMTTS2_FILES[@]}") ;;  # "both"
esac

MODELS_OK=yes
for file in "${REQUIRED[@]}"; do
    if [[ ! -s "${MODELS_DIR}/${file}" ]]; then
        MODELS_OK=no
        echo "Missing ${MODELS_DIR}/${file}"
        break
    fi
done

if [[ "$MODELS_OK" == "yes" ]]; then
    echo "Using the model files built into the image: ${MODELS_DIR}"
    ARGS+=(--model-dir "$MODELS_DIR")
else
    export HF_HOME=/data/huggingface
    mkdir -p "$HF_HOME"
    echo "Falling back to downloading models into $HF_HOME on first start:"
    echo "  bgmtts:  ~12 MB voice model + 18 MB stress model"
    echo "  bgmtts2: ~45 MB voice model (15 MB with model_size=small) + 18 MB stress model"
    echo "  bgmtts3: ~52 MB voice model (18 MB with model_size=small) + 18 MB stress model"
fi

echo "Starting BG TTS Wyoming server: ${ARGS[*]}"
exec python3 -m bgwyoming "${ARGS[@]}"
