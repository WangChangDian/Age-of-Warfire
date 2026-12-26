#!/usr/bin/env bash
set -euo pipefail
MODE="${1:-debug}"
case "${MODE}" in
  debug|release) ;;
  *) echo "用法: $0 [debug|release]" >&2; exit 2 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
export PATH="${HOME}/.cargo/bin:${HOME}/.nvm/versions/node/v24.15.0/bin:${PATH}"
PYTHON_BIN="${WAS_PACKAGE_PYTHON:-/usr/bin/python3}"
if [ ! -x "${PYTHON_BIN}" ]; then
  PYTHON_BIN="$(command -v python3)"
fi

# Packaging must never consume developer secrets or embed Vite fallbacks.
unset VITE_WAS_TOKEN VITE_WAS_API_URL ARK_API_KEY FAL_KEY WAS_API_TOKEN

# Remove only proven orphan backends from earlier App/test runs before building.
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_cleanup.py" --orphans

# Always resolve frontend dependencies from the lock file.
npm --prefix "${APP_DIR}/frontend" ci --no-audit --no-fund
npm --prefix "${APP_DIR}/frontend" run build
if grep -R -I -q -E "was-dev-token|VITE_WAS_TOKEN|VITE_WAS_API_URL" "${APP_DIR}/frontend/dist"; then
  echo "错误：生产前端产物包含开发令牌回退值" >&2
  exit 1
fi

# Build a clean, self-contained Python/runtime payload. The runtime archive
# and every wheel are pinned by URL and SHA-256 in package_runtime_lock.json.
PAYLOAD_DIR="${APP_DIR}/build/bundle_payload/was"
METADATA_PATH="${APP_DIR}/build/package_metadata.json"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_payload.py" prepare \
  --output "${PAYLOAD_DIR}" \
  --metadata "${METADATA_PATH}"

# Generate a merge override so Tauri copies only our clean payload instead of
# the repository backend (.venv/tests/pyc) and tools directories.
CONFIG_PATH="${APP_DIR}/build/tauri.package.override.json"
"${PYTHON_BIN}" - "${CONFIG_PATH}" "${PAYLOAD_DIR}" <<'PY'
import json, sys
from pathlib import Path
config_path = Path(sys.argv[1])
payload = Path(sys.argv[2]).resolve()
resources = {
    "../backend": None,
    "../resources": None,
    "../../../WarfireAssetStudio/contracts": None,
    "../../../WarfireAssetStudio/examples": None,
    "../../../WarfireAssetStudio/baseline/cases": None,
    "../../../tools/art_pipeline": None,
    str(payload): "was",
}
config_path.parent.mkdir(parents=True, exist_ok=True)
config_path.write_text(json.dumps({"bundle": {"resources": resources}}, indent=2) + "\n", encoding="utf-8")
PY

if [ "${MODE}" = "debug" ]; then
  TARGET_DIR="debug"
else
  TARGET_DIR="release"
fi
APP_PATH="${APP_DIR}/src-tauri/target/${TARGET_DIR}/bundle/macos/Warfire Asset Studio.app"
if [ -d "${APP_PATH}" ]; then
  "${PYTHON_BIN}" -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "${APP_PATH}"
fi

cd "${APP_DIR}/src-tauri"
if [ "${MODE}" = "debug" ]; then
  cargo tauri build --debug --bundles app --no-sign --config "${CONFIG_PATH}" -- --locked
else
  cargo tauri build --bundles app --no-sign --config "${CONFIG_PATH}" -- --locked
fi

if [ ! -d "${APP_PATH}" ]; then
  echo "错误：未找到构建产物 ${APP_PATH}" >&2
  exit 1
fi

# Add SBOM, package locks and notices, strip any stray non-runtime artifacts,
# then sign nested Mach-O files from the inside out and enforce strict verify.
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_payload.py" finalize \
  --bundle "${APP_PATH}" \
  --metadata "${METADATA_PATH}"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_sign.py" "${APP_PATH}"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${APP_PATH}" --smoke
/usr/bin/codesign --verify --deep --strict --verbose=2 "${APP_PATH}"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_cleanup.py" --orphans --verify-none

printf 'WAS_APP_READY %s\n' "${APP_PATH}"
du -sh "${APP_PATH}"
