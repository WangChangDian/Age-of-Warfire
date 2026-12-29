#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
export PATH="${HOME}/.nvm/versions/node/v24.15.0/bin:${PATH}"
export PYTHONPATH="${APP_DIR}/backend"
TEST_LOG="$(mktemp "${TMPDIR:-/tmp}/was-backend-tests.XXXXXX")"
trap 'rm -f "${TEST_LOG}"' EXIT
echo "[WAS] backend tests"
set +e
"${APP_DIR}/backend/.venv/bin/python" -m unittest discover -s "${APP_DIR}/backend/tests" -v 2>&1 | tee "${TEST_LOG}"
TEST_STATUS="${PIPESTATUS[0]}"
set -e
if [[ "${TEST_STATUS}" -ne 0 ]]; then
  exit "${TEST_STATUS}"
fi
if grep -Eq 'skipped=[1-9][0-9]*' "${TEST_LOG}"; then
  echo "[WAS] backend tests failed: unexpected skipped tests are not accepted" >&2
  exit 1
fi
echo "[WAS] frontend typecheck"
npm --prefix "${APP_DIR}/frontend" run typecheck
echo "[WAS] frontend build"
npm --prefix "${APP_DIR}/frontend" run build
echo "[WAS] backend unittest + frontend typecheck/build passed; Rust/UI/package checks are separate gates"
