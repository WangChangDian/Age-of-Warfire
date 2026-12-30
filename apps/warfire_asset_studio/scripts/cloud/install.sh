#!/usr/bin/env bash
set -euo pipefail
cd /workspace/Age-of-Warfire/apps/warfire_asset_studio
if [ ! -x backend/.venv/bin/python ]; then
  uv venv --python /usr/bin/python3.13 backend/.venv
fi
backend/.venv/bin/python -c 'import sys; assert sys.version_info[:2] == (3, 13), "WAS requires Python 3.13"'
uv pip install --python backend/.venv/bin/python -r backend/requirements.lock
uv pip check --python backend/.venv/bin/python
npm --prefix frontend ci --no-audit --no-fund
npm --prefix frontend run build
