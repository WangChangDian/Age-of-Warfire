#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
export PATH="${HOME}/.nvm/versions/node/v24.15.0/bin:${PATH}"
export VITE_WAS_API_URL="${VITE_WAS_API_URL:-http://127.0.0.1:${WAS_PORT:-8770}}"
export VITE_WAS_TOKEN="${VITE_WAS_TOKEN:-${WAS_API_TOKEN:-was-dev-token}}"
cd "${APP_DIR}/frontend"
if [[ "${1:-}" == "--preview" ]]; then
  npm run build
  exec npm run preview
fi
exec npm run dev
