#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ ! -f ".env" ]]; then
  echo "Missing .env. Create it first: cp .env.example .env" >&2
  exit 1
fi

PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -x ".venv/bin/python" ]]; then
  if .venv/bin/python -c 'import sys; raise SystemExit(sys.version_info < (3, 12))'; then
    PYTHON_BIN=".venv/bin/python"
  else
    echo "Existing .venv uses Python below 3.12. Recreate it with Python 3.12+." >&2
    exit 1
  fi
fi

if [[ -z "$PYTHON_BIN" ]]; then
  for candidate in python3.12 python3.13 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(sys.version_info < (3, 12))'; then
        PYTHON_BIN="$candidate"
        break
      fi
    fi
  done
fi

if [[ -z "$PYTHON_BIN" ]]; then
  echo "Python 3.12+ not found. On macOS install it with: brew install python@3.12" >&2
  exit 1
fi

if [[ ! -d ".venv" ]]; then
  "$PYTHON_BIN" -m venv .venv
fi

source .venv/bin/activate
python -m pip install -r requirements.txt

exec python -m app.main
