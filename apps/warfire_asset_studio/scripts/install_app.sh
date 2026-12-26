#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
TARGET_DIR="${1:-${HOME}/Applications}"
SKIP_BUILD="${2:-}"
BUNDLE="${APP_DIR}/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app"
PYTHON_BIN="${WAS_PACKAGE_PYTHON:-/usr/bin/python3}"
MV_BIN="${WAS_INSTALL_MV:-mv}"
DITTO_BIN="${WAS_INSTALL_DITTO:-/usr/bin/ditto}"
CODESIGN_BIN="${WAS_INSTALL_CODESIGN:-/usr/bin/codesign}"
if [ ! -x "${PYTHON_BIN}" ]; then
  PYTHON_BIN="$(command -v python3)"
fi

if [ "${SKIP_BUILD}" = "--no-build" ]; then
  if [ ! -d "${BUNDLE}" ]; then
    echo "错误：--no-build 但未找到已构建 release App: ${BUNDLE}" >&2
    exit 1
  fi
elif [ -n "${SKIP_BUILD}" ]; then
  echo "用法: $0 [target-dir] [--no-build]" >&2
  exit 2
else
  "${SCRIPT_DIR}/build_app.sh" release
fi

# Source bundle must already be a valid, self-contained, strictly signed app.
# Never silently re-sign or swallow a verification error here.
"${CODESIGN_BIN}" --verify --deep --strict --verbose=2 "${BUNDLE}"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${BUNDLE}"

DEST_DIR="${TARGET_DIR}"
DEST_APP="${DEST_DIR}/Warfire Asset Studio.app"
PREVIOUS_APP="${DEST_DIR}/Warfire Asset Studio.app.previous"
BACKUP_NEW="${DEST_DIR}/.Warfire Asset Studio.app.previous-new.$$"
mkdir -p "${DEST_DIR}"
STAGE_DIR="$(mktemp -d "${DEST_DIR}/.Warfire Asset Studio.install.XXXXXX")"
STAGING_APP="${STAGE_DIR}/Warfire Asset Studio.app"
ROLLBACK_READY=0
BACKUP_CREATED=0
BACKUP_PRESERVE_NEW=0
ROLLBACK_DONE=0
STAGE_CLEANED=0

cleanup_stage() {
  if [ "${STAGE_CLEANED}" -eq 1 ]; then
    return 0
  fi
  STAGE_CLEANED=1
  if [ -n "${STAGE_DIR:-}" ] && [ -e "${STAGE_DIR}" ]; then
    if ! /bin/rm -rf "${STAGE_DIR}"; then
      echo "警告：无法清理临时安装目录 ${STAGE_DIR}" >&2
    fi
  fi
}

remove_backup_new() {
  if [ "${BACKUP_CREATED}" -ne 1 ] || [ ! -e "${BACKUP_NEW}" ]; then
    return 0
  fi
  if [ "${BACKUP_PRESERVE_NEW}" -eq 1 ]; then
    echo "警告：保留上一版本备份 ${BACKUP_NEW}" >&2
    return 0
  fi
  if ! /bin/rm -rf "${BACKUP_NEW}"; then
    echo "警告：无法清理临时备份 ${BACKUP_NEW}" >&2
  fi
}

rollback_install() {
  # Never touch an existing installation unless this invocation moved it to a
  # real backup first. This also makes rollback safe if invoked more than once.
  if [ "${ROLLBACK_DONE}" -eq 1 ]; then
    return 0
  fi
  if [ "${ROLLBACK_READY}" -ne 1 ] || [ ! -d "${BACKUP_NEW}" ]; then
    return 0
  fi
  ROLLBACK_DONE=1
  ROLLBACK_READY=0
  echo "错误：安装未完成，正在恢复上一版本" >&2
  if [ -d "${DEST_APP}" ]; then
    if ! "${MV_BIN}" "${DEST_APP}" "${STAGE_DIR}/failed.app"; then
      BACKUP_PRESERVE_NEW=1
      echo "错误：无法隔离失败的安装副本 ${DEST_APP}；上一版本保留在 ${BACKUP_NEW}" >&2
      return 0
    fi
  fi
  if ! "${MV_BIN}" "${BACKUP_NEW}" "${DEST_APP}"; then
    BACKUP_PRESERVE_NEW=1
    echo "错误：无法恢复上一版本 ${DEST_APP}；备份保留在 ${BACKUP_NEW}" >&2
    return 0
  fi
  echo "已恢复上一版本：${DEST_APP}" >&2
}

on_exit() {
  local status=$?
  trap - EXIT
  set +e
  if [ "${status}" -ne 0 ]; then
    rollback_install
  fi
  cleanup_stage
  remove_backup_new
  exit "${status}"
}
trap on_exit EXIT

# Stop only confirmed old Warfire Asset Studio backends (orphans, installed
# bundle modules, or direct Tauri App children). Other Python processes are
# intentionally untouched.
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_cleanup.py" --installed

# Copy and verify in a sibling staging directory on the same filesystem.
"${DITTO_BIN}" "${BUNDLE}" "${STAGING_APP}"
"${CODESIGN_BIN}" --verify --deep --strict --verbose=2 "${STAGING_APP}"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${STAGING_APP}"

if [ -d "${DEST_APP}" ]; then
  if [ -e "${BACKUP_NEW}" ]; then
    echo "错误：临时备份路径已存在 ${BACKUP_NEW}" >&2
    exit 1
  fi
  "${MV_BIN}" "${DEST_APP}" "${BACKUP_NEW}"
  BACKUP_CREATED=1
  ROLLBACK_READY=1
fi
if ! "${MV_BIN}" "${STAGING_APP}" "${DEST_APP}"; then
  echo "错误：无法将新版本移动到安装位置" >&2
  exit 1
fi
if ! "${CODESIGN_BIN}" --verify --deep --strict --verbose=2 "${DEST_APP}" || \
   ! "${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${DEST_APP}"; then
  echo "错误：安装副本校验失败" >&2
  exit 1
fi

# Installation is valid. Preserve the replaced bundle as .previous and remove
# the older backup only after the new backup is safely in place.
ROLLBACK_READY=0
if [ "${BACKUP_CREATED}" -eq 1 ] && [ -d "${BACKUP_NEW}" ]; then
  if [ -d "${PREVIOUS_APP}" ]; then
    if ! "${MV_BIN}" "${PREVIOUS_APP}" "${STAGE_DIR}/older-previous.app"; then
      echo "警告：无法轮换旧备份 ${PREVIOUS_APP}；上一版本保留在 ${BACKUP_NEW}" >&2
      BACKUP_PRESERVE_NEW=1
    fi
  fi
  if [ "${BACKUP_PRESERVE_NEW}" -eq 0 ]; then
    if ! "${MV_BIN}" "${BACKUP_NEW}" "${PREVIOUS_APP}"; then
      BACKUP_PRESERVE_NEW=1
      if [ -d "${STAGE_DIR}/older-previous.app" ]; then
        if ! "${MV_BIN}" "${STAGE_DIR}/older-previous.app" "${PREVIOUS_APP}"; then
          echo "警告：无法恢复旧备份 ${PREVIOUS_APP}" >&2
        fi
      fi
      echo "警告：新版本已安装，但未能更新上一版本备份" >&2
    else
      BACKUP_CREATED=0
    fi
  fi
fi

"${PYTHON_BIN}" "${SCRIPT_DIR}/package_cleanup.py" --installed --verify-none
echo "WAS_INSTALLED ${DEST_APP}"
du -sh "${DEST_APP}"
