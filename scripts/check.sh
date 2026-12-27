#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
PYTEST_BIN="$PROJECT_DIR/.venv/bin/pytest"

cd "$PROJECT_DIR"
"$PYTHON_BIN" -m compileall -q src app.py
"$PYTEST_BIN" -v
