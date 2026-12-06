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
STRESS=$(get_opt stress small)
SPEED=$(get_opt speed 1.0)
THREADS=$(get_opt threads 0)
DEBUG=$(get_opt debug false)
DISCOVER=$(get_opt discover true)

# bgmtts 0.3.2 removed the base (100 MB) and large (238 MB) stress models — the small
# one (18 MB) is better on new text: configurations that still ask for base/large get it.
case "$STRESS" in
    base|large)
        echo "Stress model '$STRESS' was removed in bgmtts 0.3.2, using 'small' instead"
        STRESS=small
        ;;
esac

# Cache the .onnx model files in the add-on's persistent /data folder
export HF_HOME=/data/huggingface
mkdir -p "$HF_HOME"

ARGS=(
    --uri "tcp://0.0.0.0:${PORT}"
    --voice "$VOICE"
    --stress "$STRESS"
    --speed "$SPEED"
    --threads "$THREADS"
)
if [[ "$(printf '%s' "$DEBUG" | tr '[:upper:]' '[:lower:]')" == "true" ]]; then
    ARGS+=(--debug)
fi
if [[ "$(printf '%s' "$DISCOVER" | tr '[:upper:]' '[:lower:]')" == "true" ]]; then
    ARGS+=(--discover)
fi

echo "Starting BG TTS Wyoming server: ${ARGS[*]}"
echo "Model files are downloaded on first start into $HF_HOME (~12 MB voice model + 18 MB stress model)"

exec python3 -m bgwyoming "${ARGS[@]}"
