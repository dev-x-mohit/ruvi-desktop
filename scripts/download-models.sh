#!/usr/bin/env bash
set -euo pipefail

DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/ruvi/models"
VOSK_DIR="$DATA_DIR/vosk"
PIPER_DIR="$DATA_DIR/piper"

mkdir -p "$VOSK_DIR" "$PIPER_DIR"

VOSK_CHOICE="${1:-${VOSK_MODEL:-small-en-us}}"
case "$VOSK_CHOICE" in
    --en-in|en-in)
        VOSK_NAME="vosk-model-en-in-0.5"
        ;;
    --small-en-in|small-en-in)
        VOSK_NAME="vosk-model-small-en-in-0.4"
        ;;
    --lgraph|en-us-lgraph)
        VOSK_NAME="vosk-model-en-us-0.22-lgraph"
        ;;
    --large|en-us)
        VOSK_NAME="vosk-model-en-us-0.22"
        ;;
    *)
        VOSK_NAME="vosk-model-small-en-us-0.15"
        ;;
esac
VOSK_URL="https://alphacephei.com/vosk/models/${VOSK_NAME}.zip"

if [ ! -d "$VOSK_DIR/$VOSK_NAME" ]; then
    echo "Downloading Vosk model (${VOSK_NAME})..."
    TMP_ZIP="$(mktemp /tmp/vosk-XXXXXX.zip)"
    curl -fL "$VOSK_URL" -o "$TMP_ZIP"
    unzip -q "$TMP_ZIP" -d "$VOSK_DIR"
    rm -f "$TMP_ZIP"
    echo "Vosk model installed at: $VOSK_DIR/$VOSK_NAME"
else
    echo "Vosk model already present at: $VOSK_DIR/$VOSK_NAME"
fi

PIPER_VOICE="en_US-lessac-medium"
PIPER_BASE="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium"

if [ ! -f "$PIPER_DIR/${PIPER_VOICE}.onnx" ]; then
    echo "Downloading Piper voice ${PIPER_VOICE} (~63 MB)..."
    curl -fL "${PIPER_BASE}/${PIPER_VOICE}.onnx" -o "$PIPER_DIR/${PIPER_VOICE}.onnx"
    curl -fL "${PIPER_BASE}/${PIPER_VOICE}.onnx.json" -o "$PIPER_DIR/${PIPER_VOICE}.onnx.json"
    echo "Piper voice installed at: $PIPER_DIR/${PIPER_VOICE}.onnx"
else
    echo "Piper voice already present at: $PIPER_DIR/${PIPER_VOICE}.onnx"
fi
