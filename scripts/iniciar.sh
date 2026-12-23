#!/usr/bin/env bash
# Prende la página web en http://127.0.0.1:8000. Ctrl+C la apaga.
set -euo pipefail
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1  # los modelos ya están descargados: no consultar la red al arrancar
uv run python scripts/09_web.py "$@"
