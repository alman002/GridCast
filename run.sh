#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  if command -v uv >/dev/null; then uv venv --python 3.12 .venv
  else "${PYTHON:-python3}" -m venv .venv; fi
fi
if ! .venv/bin/python -c 'import plotly' >/dev/null 2>&1; then
  if command -v uv >/dev/null; then uv pip install --python .venv/bin/python -r requirements-demo.txt
  else .venv/bin/python -m pip install -r requirements-demo.txt; fi
fi
exec .venv/bin/python -m gridcast.app "$@"
