#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
export PATH="${HOME}/.nvm/versions/node/v24.15.0/bin:${PATH}"
export PYTHONPATH="${APP_DIR}/backend"
echo "[WAS] backend tests"
"${APP_DIR}/backend/.venv/bin/python" -m unittest discover -s "${APP_DIR}/backend/tests" -v
echo "[WAS] frontend typecheck"
npm --prefix "${APP_DIR}/frontend" run typecheck
echo "[WAS] frontend build"
npm --prefix "${APP_DIR}/frontend" run build
echo "[WAS] backend unittest + frontend typecheck/build passed; Rust/UI/package checks are separate gates"
