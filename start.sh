#!/usr/bin/env bash
# ==============================================================================
# Start Interactive Shell Learning Playground inside WSL2 Ubuntu-24.04
# ==============================================================================
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8765}"

bash "$SCRIPT_DIR/scripts/init_lab_data.sh"
exec python3 "$SCRIPT_DIR/server.py" --host 0.0.0.0 --port "$PORT"
