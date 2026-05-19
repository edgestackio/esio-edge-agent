#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# prompt.sh — Edge CLI interactive prompt
#
# Preferred: runs inside the esio-edge-cli Docker container so it uses
#   internal service hostnames (esio-edge-core:8000, mosquitto:1883, etc.)
#   without requiring any host port bindings.
#
# Fallback: runs locally against the exposed host port when the Docker
#   stack is not running.
#
# Usage:
#   bin/prompt.sh                   # Docker if running, else local :8800
#   bin/prompt.sh --url http://...  # override CORE_URL
#   CORE_URL=http://... bin/prompt.sh
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Docker mode (preferred) ───────────────────────────────────────────────────
if docker ps --format '{{.Names}}' 2>/dev/null | grep -q '^esio-edge-cli$'; then
    exec docker exec -it esio-edge-cli python cli.py "$@"
fi

# ── Local fallback ────────────────────────────────────────────────────────────
CLI_DIR="$SCRIPT_DIR/../esio-edge-cli"

if [ ! -d "$CLI_DIR" ]; then
    echo "Error: esio-edge-cli not found at $CLI_DIR" >&2
    exit 1
fi

if ! command -v uv &>/dev/null; then
    echo "Error: 'uv' not found. Install: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
fi

# Local mode uses the exposed host port (8800 by default)
export CORE_URL="${CORE_URL:-http://localhost:8800}"
cd "$CLI_DIR"
exec uv run python cli.py "$@"
