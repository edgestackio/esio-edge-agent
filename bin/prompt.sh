#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# prompt.sh — Edge CLI interactive prompt
#
# Usage:
#   bin/prompt.sh                                  # connects to http://localhost:8800 (docker-compose default)
#   bin/prompt.sh --url http://192.168.1.10:8800   # custom core URL
#   CORE_URL=http://localhost:8800 bin/prompt.sh   # via env var
#
# Edge service ports: 8800 (core), 8801 (spb-bridge), 8802 (registration)
# Ports 8800+ are reserved for edge services to avoid conflicts with cloud services.
#
# Requires: uv (installed with the edge environment)
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLI_DIR="$SCRIPT_DIR/../esio-edge-cli"

if [ ! -d "$CLI_DIR" ]; then
    echo "Error: esio-edge-cli not found at $CLI_DIR" >&2
    exit 1
fi

if ! command -v uv &>/dev/null; then
    echo "Error: 'uv' not found. Install it: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
fi

cd "$CLI_DIR"
exec uv run python cli.py "$@"
