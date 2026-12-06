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

VOICE=$(get_opt voice woman)
PORT=$(get_opt port 10300)
MODEL=$(get_opt model both)
MODEL_SIZE=$(get_opt model_size full)
SPEED=$(get_opt speed 1.0)
THREADS=$(get_opt threads 0)
DEBUG=$(get_opt debug false)
DISCOVER=$(get_opt discover true)

# Since bgmtts 0.3.2 there is a single 18 MB stress model and it is always used,
# so there is nothing to configure here (a leftover "stress" value in the stored
# options from an older version is simply ignored).

# Cache the .onnx model files in the add-on's persistent /data folder
export HF_HOME=/data/huggingface
mkdir -p "$HF_HOME"

ARGS=(
    --uri "tcp://0.0.0.0:${PORT}"
    --voice "$VOICE"
    --models "$MODEL"
    --speed "$SPEED"
    --threads "$THREADS"
)
if [[ "$(printf '%s' "$MODEL_SIZE" | tr '[:upper:]' '[:lower:]')" == "small" ]]; then
    ARGS+=(--bgmtts2-small)
fi
if [[ "$(printf '%s' "$DEBUG" | tr '[:upper:]' '[:lower:]')" == "true" ]]; then
    ARGS+=(--debug)
fi
if [[ "$(printf '%s' "$DISCOVER" | tr '[:upper:]' '[:lower:]')" == "true" ]]; then
    ARGS+=(--discover)
fi

echo "Starting BG TTS Wyoming server: ${ARGS[*]}"
echo "Model files are downloaded on first start into $HF_HOME"
echo "  bgmtts:  ~12 MB voice model + 18 MB stress model"
echo "  bgmtts2: ~45 MB voice model (15 MB with model_size=small) + 18 MB stress model"

exec python3 -m bgwyoming "${ARGS[@]}"
