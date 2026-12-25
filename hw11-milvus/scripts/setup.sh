#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
VENV="$HOME/.cache/bookstore-hw11/venv"
PYTHON="${HW11_PYTHON:-python3.12}"
if [[ ! -x "$VENV/bin/python" ]]; then
  "$PYTHON" -m venv "$VENV"
fi
if command -v uv >/dev/null; then
  uv pip install --python "$VENV/bin/python" -r requirements.txt
else
  "$VENV/bin/python" -m pip install -r requirements.txt
fi
