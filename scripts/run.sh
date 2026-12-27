#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"

if [ ! -x "$PYTHON_BIN" ]; then
    echo "Error: Python virtual environment not found at $PROJECT_DIR/.venv" >&2
    echo "Run: uv venv --python 3.11 .venv && uv pip install --python .venv/bin/python -r requirements.txt" >&2
    exit 1
fi

exec "$PYTHON_BIN" "$PROJECT_DIR/app.py" "$@"
