#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "Python 3.11+ nicht gefunden." >&2
  exit 1
fi
export NOVA_ALLOW_MULTI_SERVE=1
exec "$PY" nova.py --serve --port 18793
