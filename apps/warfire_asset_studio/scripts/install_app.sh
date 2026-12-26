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

DEST_DIR="${TARGET_DIR}"
DEST_APP="${DEST_DIR}/Warfire Asset Studio.app"
PREVIOUS_APP="${DEST_DIR}/Warfire Asset Studio.app.previous"

case "${SKIP_BUILD}" in
  ""|"--no-build") ;;
  *)
    echo "用法: $0 [target-dir] [--no-build]" >&2
    exit 2
    ;;
esac

# Recover any interrupted install before touching the build or source bundle.
# A hard kill (SIGKILL/power loss) can leave a staging journal with a
# recognizable .previous-new.*/.previous-old.* backup beside it. Recovery is
# idempotent and never removes the only remaining copy of an old App.
if [ -d "${DEST_DIR}" ]; then
"${PYTHON_BIN}" - "${DEST_DIR}" <<'PY'
import json
import os
import shutil
import sys
from pathlib import Path

root = Path(sys.argv[1])
DEST = root / "Warfire Asset Studio.app"
PREV = root / "Warfire Asset Studio.app.previous"
STAGE_PREFIX = ".Warfire Asset Studio.install."
NEW_PREFIX = ".Warfire Asset Studio.app.previous-new."
OLD_PREFIX = ".Warfire Asset Studio.app.previous-old."


def lexists(path):
    try:
        os.lstat(str(path))
        return True
    except FileNotFoundError:
        return False


def is_real_dir(path):
    return lexists(path) and not os.path.islink(str(path)) and os.path.isdir(str(path))


def fsync_dir(path):
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def remove_path(path):
    if not lexists(path):
        return
    if os.path.islink(str(path)) or not os.path.isdir(str(path)):
        os.unlink(str(path))
    else:
        shutil.rmtree(str(path))
    fsync_dir(root)


def move(src, dst):
    os.replace(str(src), str(dst))
    fsync_dir(root)


def warn(message):
    sys.stderr.write("警告：" + message + "\n")


def read_journal(stage_dir):
    path = stage_dir / "install-journal.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def recover_journal_transaction(tx, stage_dir, journal):
    phase = str(journal.get("phase", ""))
    had_dest = journal.get("had_dest")
    bnew = root / (NEW_PREFIX + tx)
    bold = root / (OLD_PREFIX + tx)
    committed = phase in ("verified", "rotating", "previous_installed")

    if committed:
        if not lexists(DEST):
            if lexists(bnew):
                move(bnew, DEST)
                if lexists(bold) and not lexists(PREV):
                    move(bold, PREV)
                remove_path(stage_dir)
                warn("中断的安装事务 %s 已恢复上一版本 %s" % (tx, DEST))
                return
            raise RuntimeError("verified transaction %s has neither installed app nor backup" % tx)
        if lexists(bnew):
            if lexists(PREV):
                if not lexists(bold):
                    move(PREV, bold)
                else:
                    warn("保留可识别备份 %s，未自动覆盖" % bnew)
                    return
            if not lexists(PREV):
                move(bnew, PREV)
            else:
                warn("保留可识别备份 %s，未自动覆盖" % bnew)
                return
        if lexists(bold):
            if lexists(PREV):
                remove_path(bold)
            else:
                warn("保留较早版本备份 %s" % bold)
                return
        if is_real_dir(stage_dir):
            remove_path(stage_dir)
        warn("已校验的安装事务 %s 已补齐 .previous 轮换并清理" % tx)
        return

    if lexists(bnew):
        if lexists(DEST):
            if not is_real_dir(stage_dir):
                os.makedirs(str(stage_dir), exist_ok=True)
            move(DEST, stage_dir / "discarded-new.app")
        move(bnew, DEST)
        if lexists(bold):
            if not lexists(PREV):
                move(bold, PREV)
            else:
                warn("保留较早版本备份 %s" % bold)
                return
        if is_real_dir(stage_dir):
            remove_path(stage_dir)
        warn("中断的安装事务 %s 已回滚到上一版本 %s" % (tx, DEST))
        return

    if had_dest is False and phase == "placing_new" and lexists(DEST):
        if not is_real_dir(stage_dir):
            os.makedirs(str(stage_dir), exist_ok=True)
        move(DEST, stage_dir / "discarded-new.app")
    if lexists(bold):
        if not lexists(PREV):
            move(bold, PREV)
        else:
            warn("保留较早版本备份 %s" % bold)
            return
    if is_real_dir(stage_dir):
        remove_path(stage_dir)


def recover_without_journal(tx, stage_dir):
    bnew = root / (NEW_PREFIX + tx)
    bold = root / (OLD_PREFIX + tx)
    if lexists(bnew):
        if not lexists(DEST):
            move(bnew, DEST)
            if lexists(bold) and not lexists(PREV):
                move(bold, PREV)
            elif lexists(bold):
                warn("保留较早版本备份 %s" % bold)
            if is_real_dir(stage_dir):
                remove_path(stage_dir)
            warn("检测到遗留备份 %s，已恢复到 %s" % (bnew, DEST))
            return
        if not lexists(PREV):
            move(bnew, PREV)
            if lexists(bold):
                warn("保留较早版本备份 %s" % bold)
            if is_real_dir(stage_dir):
                remove_path(stage_dir)
            warn("检测到遗留备份 %s，已保留为 %s" % (bnew, PREV))
            return
        warn("保留可识别备份 %s；.previous 已占用，未覆盖" % bnew)
        return
    if lexists(bold):
        if not lexists(PREV):
            move(bold, PREV)
            if is_real_dir(stage_dir):
                remove_path(stage_dir)
            warn("检测到遗留较早版本备份，已恢复为 %s" % PREV)
        else:
            warn("保留较早版本备份 %s" % bold)
        return
    if is_real_dir(stage_dir):
        remove_path(stage_dir)


tx_ids = set()
for name in os.listdir(str(root)):
    if name.startswith(STAGE_PREFIX):
        tx_ids.add(name[len(STAGE_PREFIX):])
    elif name.startswith(NEW_PREFIX):
        tx_ids.add(name[len(NEW_PREFIX):])
    elif name.startswith(OLD_PREFIX):
        tx_ids.add(name[len(OLD_PREFIX):])

for tx in sorted(tx_ids):
    stage_dir = root / (STAGE_PREFIX + tx)
    journal = read_journal(stage_dir) if is_real_dir(stage_dir) else {}
    if journal:
        recover_journal_transaction(tx, stage_dir, journal)
    else:
        recover_without_journal(tx, stage_dir)
PY
fi

if [ "${SKIP_BUILD}" = "--no-build" ]; then
  if [ ! -d "${BUNDLE}" ]; then
    echo "错误：--no-build 但未找到已构建 release App: ${BUNDLE}" >&2
    exit 1
  fi
else
  "${SCRIPT_DIR}/build_app.sh" release
fi

# Source bundle must already be a valid, self-contained, strictly signed app.
# Never silently re-sign or swallow a verification error here.
"${CODESIGN_BIN}" --verify --deep --strict --verbose=2 "${BUNDLE}"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${BUNDLE}"

mkdir -p "${DEST_DIR}"
STAGE_DIR="$(mktemp -d "${DEST_DIR}/.Warfire Asset Studio.install.XXXXXX")"
TX_ID="${STAGE_DIR##*.install.}"
STAGING_APP="${STAGE_DIR}/Warfire Asset Studio.app"
BACKUP_NEW="${DEST_DIR}/.Warfire Asset Studio.app.previous-new.${TX_ID}"
PREVIOUS_OLD="${DEST_DIR}/.Warfire Asset Studio.app.previous-old.${TX_ID}"
JOURNAL="${STAGE_DIR}/install-journal.json"
ROLLBACK_READY=0
BACKUP_CREATED=0
BACKUP_PRESERVE_NEW=0
ROLLBACK_DONE=0
STAGE_CLEANED=0
HAD_DEST=0
HAD_PREVIOUS=0

fsync_dir() {
  "${PYTHON_BIN}" - "$1" <<'PY' >/dev/null 2>&1 || true
import os
import sys

try:
    fd = os.open(sys.argv[1], os.O_RDONLY)
except OSError:
    raise SystemExit(0)
try:
    os.fsync(fd)
except OSError:
    pass
finally:
    os.close(fd)
PY
}

write_journal() {
  local phase="$1"
  "${PYTHON_BIN}" - "${JOURNAL}" "${TX_ID}" "${phase}" "${HAD_DEST}" "${HAD_PREVIOUS}" <<'PY'
import json
import os
import sys

path, tx_id, phase, had_dest, had_previous = sys.argv[1:6]
data = {
    "tx": tx_id,
    "phase": phase,
    "had_dest": had_dest == "1",
    "had_previous": had_previous == "1",
}
directory = os.path.dirname(path) or "."
tmp = path + ".tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    try:
        dir_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass
finally:
    if os.path.exists(tmp):
        try:
            os.unlink(tmp)
        except OSError:
            pass
PY
}

cleanup_stage() {
  if [ "${STAGE_CLEANED}" -eq 1 ]; then
    return 0
  fi
  STAGE_CLEANED=1
  if [ -n "${STAGE_DIR:-}" ] && [ -e "${STAGE_DIR}" ]; then
    if ! /bin/rm -rf "${STAGE_DIR}"; then
      echo "警告：无法清理临时安装目录 ${STAGE_DIR}" >&2
    else
      fsync_dir "${DEST_DIR}"
    fi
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
  fsync_dir "${DEST_DIR}"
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
  # A backup is never deleted on exit: if it was not moved into .previous
  # (success) or back to DEST_APP (rollback), it is the only old copy left.
  if [ "${BACKUP_CREATED}" -eq 1 ] && [ -e "${BACKUP_NEW}" ]; then
    echo "警告：保留上一版本备份 ${BACKUP_NEW}" >&2
  fi
  if [ -e "${PREVIOUS_OLD}" ]; then
    echo "警告：保留较早版本备份 ${PREVIOUS_OLD}" >&2
  fi
  exit "${status}"
}
trap on_exit EXIT

if [ -d "${DEST_APP}" ]; then
  HAD_DEST=1
fi
if [ -d "${PREVIOUS_APP}" ]; then
  HAD_PREVIOUS=1
fi
write_journal "staging"

# Copy and verify in a sibling staging directory on the same filesystem.
# The old App and old service remain untouched until every staging check passes.
"${DITTO_BIN}" "${BUNDLE}" "${STAGING_APP}"
"${CODESIGN_BIN}" --verify --deep --strict --verbose=2 "${STAGING_APP}"
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${STAGING_APP}"

if [ -d "${DEST_APP}" ]; then
  HAD_DEST=1
else
  HAD_DEST=0
fi
if [ -d "${PREVIOUS_APP}" ]; then
  HAD_PREVIOUS=1
else
  HAD_PREVIOUS=0
fi
write_journal "backing_up"

# Stop only confirmed old Warfire Asset Studio backends (orphans, installed
# bundle modules, or direct Tauri App children). Other Python processes are
# intentionally untouched. This is the only terminating cleanup invocation.
"${PYTHON_BIN}" "${SCRIPT_DIR}/package_cleanup.py" --installed

# Move the old App aside using a journaled, recoverable transaction.
if [ "${HAD_DEST}" -eq 1 ]; then
  if [ -e "${BACKUP_NEW}" ]; then
    echo "错误：临时备份路径已存在 ${BACKUP_NEW}" >&2
    exit 1
  fi
  if ! "${MV_BIN}" "${DEST_APP}" "${BACKUP_NEW}"; then
    echo "错误：无法备份当前版本 ${DEST_APP}" >&2
    exit 1
  fi
  fsync_dir "${DEST_DIR}"
  BACKUP_CREATED=1
  ROLLBACK_READY=1
fi
write_journal "placing_new"
if ! "${MV_BIN}" "${STAGING_APP}" "${DEST_APP}"; then
  echo "错误：无法将新版本移动到安装位置" >&2
  exit 1
fi
fsync_dir "${DEST_DIR}"
if ! "${CODESIGN_BIN}" --verify --deep --strict --verbose=2 "${DEST_APP}" || \
   ! "${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${DEST_APP}"; then
  echo "错误：安装副本校验失败" >&2
  exit 1
fi

# Final verification passed. From here on this is a committed install, not a
# rollback candidate; the journal lets the next run finish the rotation.
write_journal "verified"
ROLLBACK_READY=0

# Installation is valid. Rotate the replaced bundle into .previous through a
# journaled temporary sibling name; the older .previous is removed only after
# the new backup is safely in place.
write_journal "rotating"
if [ "${BACKUP_CREATED}" -eq 1 ] && [ -d "${BACKUP_NEW}" ]; then
  if [ -d "${PREVIOUS_APP}" ]; then
    if [ -e "${PREVIOUS_OLD}" ]; then
      BACKUP_PRESERVE_NEW=1
      echo "警告：临时备份路径已存在 ${PREVIOUS_OLD}；上一版本保留在 ${BACKUP_NEW}" >&2
    elif ! "${MV_BIN}" "${PREVIOUS_APP}" "${PREVIOUS_OLD}"; then
      BACKUP_PRESERVE_NEW=1
      echo "警告：无法轮换旧备份 ${PREVIOUS_APP}；上一版本保留在 ${BACKUP_NEW}" >&2
    else
      fsync_dir "${DEST_DIR}"
    fi
  fi
  if [ "${BACKUP_PRESERVE_NEW}" -eq 0 ] && [ ! -e "${PREVIOUS_APP}" ]; then
    if ! "${MV_BIN}" "${BACKUP_NEW}" "${PREVIOUS_APP}"; then
      BACKUP_PRESERVE_NEW=1
      if [ -d "${PREVIOUS_OLD}" ]; then
        if ! "${MV_BIN}" "${PREVIOUS_OLD}" "${PREVIOUS_APP}"; then
          echo "警告：无法恢复旧备份 ${PREVIOUS_APP}；备份保留在 ${PREVIOUS_OLD}" >&2
        else
          fsync_dir "${DEST_DIR}"
        fi
      fi
      echo "警告：新版本已安装，但未能更新上一版本备份" >&2
    else
      fsync_dir "${DEST_DIR}"
      BACKUP_CREATED=0
      write_journal "previous_installed"
      if [ -d "${PREVIOUS_OLD}" ]; then
        if ! /bin/rm -rf "${PREVIOUS_OLD}"; then
          echo "警告：无法清理较早版本备份 ${PREVIOUS_OLD}" >&2
        else
          fsync_dir "${DEST_DIR}"
        fi
      fi
    fi
  fi
fi

"${PYTHON_BIN}" "${SCRIPT_DIR}/package_cleanup.py" --installed --verify-none
echo "WAS_INSTALLED ${DEST_APP}"
du -sh "${DEST_APP}"
