#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ROOT="$(cd "${APP_DIR}/../.." && pwd)"
PYTHON_BIN="${WAS_BACKEND_PYTHON:-${APP_DIR}/backend/.venv/bin/python}"
PORT="${WAS_PORT:-8770}"
TOKEN="${WAS_API_TOKEN:-was-dev-token}"
WORKSPACE="${WAS_WORKSPACE:-${ROOT}/build/warfire_asset_studio_workspace}"
export PYTHONPATH="${APP_DIR}/backend${PYTHONPATH:+:${PYTHONPATH}}"
export WAS_API_TOKEN="${TOKEN}"
exec "${PYTHON_BIN}" -m warfire_asset_studio --host 127.0.0.1 --port "${PORT}" --workspace "${WORKSPACE}" "$@"
