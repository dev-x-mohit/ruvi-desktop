#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_FILE="$APPS_DIR/ruvi-desktop.desktop"

mkdir -p "$APPS_DIR"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=RŪVI
Comment=Lunar Rabbit Desktop AI Companion
Exec=$PROJECT_DIR/scripts/run.sh
Terminal=false
Categories=Utility;AudioVideo;
StartupNotify=true
EOF

echo "Installed user desktop entry: $DESKTOP_FILE"
